# Spec Delta: Supreme Court E-Library as a fallback source for Republic Acts

Status: implemented (2026-12-08; approved 2026-12-08). Plan: tasks/sources-expansion-plan.md; tasks: tasks/elibrary-fallback-todo.md.

## Objective
When a Republic Act in the registry is not on Lawphil, collect it from the Supreme Court E-Library
(`https://elibrary.judiciary.gov.ph`) instead, with the same evidence, checks, review and export as a Lawphil Act.
The user is the dataset owner: they record an E-Library address for an entry once; collection uses it only when
Lawphil answers *not found*. Success: an entry whose Lawphil page is missing ends up collected, checked, reviewable
and exported, and every record states which source it came from.

Requested by the project owner on 2026-12-08 ("if a specific law is not on Lawphil, import it from the E-Library").
It changes the "Lawphil only" decision (docs/17) and moves one item out of the docs/01 deferred list.

## Current behavior
- One source. `url_policy.check_lawphil_url` rejects every non-Lawphil URL, including redirect hops
  (`lawphil/http_client.py`).
- `law_registry.target_url` is the only address. `sources` already exists, with `key`, `base_url` and
  `allowed_hosts_json`, but only holds `lawphil`.
- An entry that Lawphil answers 404 for fails with `not_found` (docs/05).
- The Act parser (`LawphilStatuteParser`) and the `coverage` and `fidelity` checks read Lawphil's `<p>` markup.
- Export records carry `source_url` but no source key. Export schema `1.1` (`services/export/files.py`).

## What I found on the site (checked 2026-12-08, 6 requests about 2 s apart)
- Public. No login needed for document pages. `/robots.txt` returns 404, so the site sets no crawler rules.
  The site sets `ci_session`/`csrf` cookies, but pages load without them.
- A stable address for each document: `/thebookshelf/showdocs/2/<id>` for Republic Acts, `/showdocs/1/<id>` for
  decisions. A printer version is at `/thebookshelf/showdocsfriendly/2/<id>`.
- Server-rendered HTML in UTF-8, not a PDF. The Act is inside `div.single_content`: a caption like
  `[ REPUBLIC ACT NO. 10863, May 30, 2016 ]` in an `<H2>`, the title in an `<H3>`, then one `div[align=JUSTIFY]`.
  Sections are separated by `<br><br>`, labels are `SECTION 100.` or `SEC. 101.`, headings are in `<center>`, and
  the signatures are in `<table>`.
- RA 10863 is at `showdocs/2/68014`, from SECTION 100 through SEC. 1805 plus the signatures. So the same Act
  exists on both sites, which allows a cross-source comparison.
- The National Administrative Register (agency issuances) ends at 2019, so BOC CAO 09-2020 and FDA AO 2020-0017
  are not expected there.

## New behavior
1. **Source.** The seed adds the source `elibrary`, with allowed host `elibrary.judiciary.gov.ph`.
2. **Fallback address.** `law_registry.fallback_url` is a new nullable column. It can be set from the seed JSON
   (optional field) and through `PATCH /registry/{id}`. It is validated by a new E-Library URL policy:
   - HTTPS only, exact host, no port, no userinfo, no query.
   - Path must be exactly `/thebookshelf/showdocs/2/<digits>`.
   - Allowed only on `republic_act` entries.
3. **Collection order.** Fetch `target_url`. If and only if that fetch fails with `not_found` and `fallback_url`
   is set, fetch `fallback_url`. Any other Lawphil failure is reported as it is today, and the E-Library is not
   tried. Those failures are rate limit, 5xx, timeout, bad redirect, size or content type.
4. **Fetcher.** It follows the same rules as Lawphil and gets its own throttle:
   - At least 1 s between E-Library requests, one at a time.
   - 30 s timeout, 3 retries honouring `Retry-After`, 20 MiB limit.
   - At most 5 redirects, each hop checked by the E-Library policy.
   - Cookies are not stored or sent.
   - The same User-Agent string as Lawphil.
5. **Parser.** `ElibraryStatuteParser` (`elibrary-statute/1`) reads `div.single_content` into the same unit kinds
   as the Lawphil parser: caption, heading, section, attestation. An unknown layout is quarantined
   (`unknown_layout`), never guessed.
6. **Checks.** These checks are the same as for Lawphil: layout, identity (Act number from the caption), extraction,
   metadata and integrity. Coverage and fidelity use E-Library-specific independent readers of the same HTML. A
   failed blocking check quarantines the version, as it does today.
7. **Provenance.** `document_versions.source_key` is a new column, backfilled with `lawphil`. The raw bytes, hash
   and final URL are kept as they are today. Export records add `source_key`, which raises the export schema to
   `1.2`. The manifest lists the sources used.
8. **UI.**
   - Sources page: shows and edits the fallback address.
   - Document view and source proof: name the source and link to the address actually used.
   - Scraping page: an item collected from the fallback says so.

## Success criteria
- Collecting an entry whose Lawphil fetch returns 404 and that has a valid `fallback_url` produces a version with
  `source_key = elibrary` and passes every check. Test: fake scraper plus the saved E-Library fixture.
- Lawphil 404 with no `fallback_url` still fails with `not_found`. Lawphil 429/5xx/timeout does not touch the
  E-Library (the test asserts zero E-Library requests).
- Using the saved RA 10863 fixtures from both sites, both parsers return the same section labels in the same order.
  Each section's whitespace-normalized text matches, apart from differences listed by name in the fixture's
  `EXPECTED.md`. Any unlisted difference fails the test.
- The E-Library URL policy rejects: `http`, other hosts (including `elibrary.judiciary.gov.ph.evil.com`), ports,
  userinfo, query strings, `showdocsfriendly`, category ≠ 2, non-digit ids, `..` and `%`. These are checked for the
  registry value and for every redirect hop.
- The migration upgrades an existing database without data loss. Existing versions read `source_key = lawphil`.
  Downgrade is not offered (docs/06 backup rule).
- Unchanged:
  - All existing tests pass.
  - Lawphil fetching, parsing and export output are unchanged, apart from the added `source_key` field.
  - Fixture fidelity for Lawphil Acts is unchanged.
- Docs updated: 04 (second adapter), 05 (registry contract, sources), 06 (columns), 07 (PATCH field),
  10 (schema 1.2), 11 (E-Library access policy), 17 (decision row).

## Boundaries (deltas only; AGENTS.md otherwise applies)
- Always:
  - Fetch only addresses written in the registry; no searching or listing pages.
  - Keep the original bytes.
  - Record the source on every version.
- Ask first:
  - Any new Python dependency. None is expected; `selectolax` already parses HTML.
  - Collecting decisions from the E-Library.
  - Using the printer-friendly page instead of `showdocs`.
- Never:
  - Crawl the bookshelf, run the site search, or follow links found in pages.
  - Fall back on errors other than `not_found`.
  - Let a fallback overwrite a version from a different source without the normal versioning rules.
  - Treat the E-Library text as a consolidated (amended) version.

## Out of scope (deferred)
- E-Library **decisions**: they need a separate decision parser and fixtures. Next delta, if wanted.
- Automatic lookup of the E-Library address (search or index). The specs forbid discovery.
- Choosing E-Library first even when Lawphil has the Act. Fallback only for now.
- BOC, FDA and PNTR documents and PDF import. Separate spec: "manual file import with provenance".
- Comparing sources automatically for every Act. Only the RA 10863 fixture comparison is in scope.

## Assumptions (confirmed 2026-12-08)
1. Republic Acts only in this version; decisions are deferred.
2. The fallback is used only for `not_found`, not for other Lawphil errors.
3. You enter the E-Library address yourself, in the seed JSON or the Sources page. Nothing is guessed.
4. The two RA 10863 pages (E-Library page and Lawphil copy) may be saved as test fixtures, like the existing
   Lawphil fixtures.
5. One new migration (0008) adds two nullable or defaulted columns. A backup before upgrading follows the existing
   rule.

## Decisions (2026-12-08, owner approved the recommendations)
1. Republic Acts only; E-Library decisions are the next delta.
2. Lawphil stays primary: if an Act later appears on Lawphil, the next collection creates a Lawphil version under the
   normal versioning rules, and the UI shows the source change.
3. Exports include E-Library Acts by default, with `source_key` on every record.
