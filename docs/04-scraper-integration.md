# Existing Lawphil scraper integration
## Existing code: CaseLens (inspected 2026-12-06)
The existing scraper is the Lawphil module of CaseLens, a separate local project (`backend/caselens/infrastructure/lawphil/`, commit `f6b28a5`, 2026-10-29). It collects Supreme Court decisions (`/judjuris/`) only; it has no statute support. Decision: **copy** the needed files into this project; do not import the CaseLens package (its requirements include `openai`, `groq` and `google-genai`, which this project forbids).

| CaseLens file | What it does | Plan |
|---|---|---|
| `lawphil/html_decoding.py` | `decode_html(bytes, content_type)`: header charset, then `<meta>` charset, then UTF-8, then Windows-1252. Lawphil pages are Windows-1252 with no header charset. | Copy unchanged |
| `lawphil/http_client.py` | `ThrottledPageClient`: sync httpx, min interval 1 s, 3 retries with 1/2/4 s backoff on transport errors, 429 and 5xx; 404 returns `None`; returns decoded text | Copy, then change (gaps below) |
| `lawphil/url_scheme.py` | Decision file-name parsing (`gr_180046_2009.html`, `gr_l-10854_1960.html`, suffixes) and `/judjuris/` URL check; month-index helpers | Copy decision parts; month-index helpers not needed (no catalog) |
| `lawphil/html_parser.py` | `LawphilCaseParser` v7: caption, G.R. numbers, date, doc type, ponente, body, ruling, footnotes, separate opinions, cited cases/statutes; old and post-2016 layouts | Copy unchanged with its helpers |
| `lawphil/separate_opinions.py` | Older-layout separate opinions | Copy unchanged |
| `domain/services/` `gr_label`, `cited_case_extractor`, `disposition_classifier`, `dispositive_extractor`, `ruling_locator`, `statute_extractor`, `text_normalizer`; `domain/entities`, `value_objects`, `errors` (needed parts) | Regex/dataclass helpers used by the parser; no network, no AI | Copy the parts the parser imports |
| `lawphil/case_source.py`, `catalog_*` | Finds decisions by G.R. number via the catalog and month indexes | Do not copy; the registry holds the URL |
| `infrastructure/config.py` | pydantic-settings `Settings` | Do not copy; pass settings explicitly |

Copy rules: place under `app/infrastructure/scrapers/lawphil/`; each copied file starts with a comment naming its CaseLens path and commit; write characterization tests from CaseLens's decision fixtures (`tests/fixtures/gr_*.html` and `EXPECTED.md`) before changing any copied file; keep `PARSER_VERSION` and bump it on any output change. Dependencies to pin from CaseLens: `httpx==0.28.1`, `selectolax==0.4.13`.

### Gaps against this specification, and how they are closed
CaseLens's `get_text` is kept unchanged (characterization tests); production uses `ThrottledPageClient.get_raw`, added to the copied file, through `LawphilScraper` (`lawphil/adapter.py`).
1. Raw bytes, final URL, status and content type: `get_raw` returns them as `ScrapeResult`. Transfer compression (gzip/br) is undone; charset bytes are untouched. `decode_html` is used only for parsing.
2. Redirects: followed by hand, at most 5; every hop must pass `url_policy.check_lawphil_url`.
3. Size: body capped at 20 MiB after decompression; a larger declared `Content-Length` is refused before reading.
4. Retry: see Retry policy below.
5. Sync client: run via `asyncio.to_thread`, one request in flight.
6. User agent: `tx-dataset-scraper/0.1 (local research dataset tool)`.
7. Statutes: URL policy accepts `/statutes/repacts/`; `republic_act` entries are parsed by the statute parser (M4) and checked like decisions (docs/08).
8. Still open: resolved-address (private/loopback IP, DNS rebinding) checks from docs/11; the exact-host rule is the only guard until the security milestone.

## Target adapter contract
```python
from typing import Protocol
from dataclasses import dataclass

@dataclass(frozen=True)
class ScrapeResult:
    requested_url: str
    final_url: str
    raw_bytes: bytes
    content_type: str
    status_code: int

class Scraper(Protocol):
    async def scrape(self, url: str) -> ScrapeResult: ...
```
One Lawphil adapter serves both document types; the URL policy accepts only `/statutes/repacts/` and `/judjuris/` paths. Never fabricate raw bytes or fetch twice unnecessarily. Synchronous calls use a bounded thread pool. Apply timeouts at the network layer.
## Processing sequence
1. Resolve registry target and validate URL.
2. Fetch through the adapter with bounded rate and timeout.
3. Check response type and identity. A failed fetch, wrong content type, parse failure or identity mismatch persists nothing (no file, no rows) and returns a safe error code; keeping failed artifacts for inspection comes with quarantine in the validation milestone.
4. Hash bytes and atomically preserve original artifact.
5. Decode with `decode_html`, then parse with the parser for the document type (statute parser or `LawphilCaseParser`); retain titles and source locators.
6. Run deterministic checks; persist version, sections/blocks and validation results.
7. Mark item unchanged, collected, quarantined, failed or cancelled; emit progress.
## Retry policy
Retry network failures, 408, 429 and 500/502/503/504; exponential backoff (1, 2, 4 s) plus up to 0.5 s jitter, maximum three retries. `Retry-After` (seconds or HTTP date) replaces the backoff when present; if it asks for more than 60 s the fetch stops with `rate_limited` instead of retrying early. A corrupt compressed body fails without retry. Do not retry permanent 4xx or validation failures automatically. One in-flight request to Lawphil, at least one second apart; slow down further on 429. Check robots.txt before first collection. No evasion. Record attempt counts and safe error codes.
## Parser strategy
**Decisions:** reuse `LawphilCaseParser` output; map it to ordered typed blocks (caption, body, ruling, footnote, opinion). **Acts:** new statute parser. Use HTML structure and explicit legal section boundaries; keep Title → Chapter → Article → Section hierarchy; preserve paragraphs, lists, tables, annexes, approval date and signatories. In amending Acts, text quoted after "is hereby amended to read as follows" stays inside the amending section; it is never split out as the amending Act's own sections. Section numbers may jump between chapters (RA 10863 uses 100, 101 … 200 …); gap checks are per chapter. Page layouts differ by era; a page matching no known layout is quarantined, not guessed. Repeated section labels use ordinal plus hierarchy, never silently merge. Strip only the Lawphil footer/watermark, never legal wording. Store parser version; reprocessing must preserve previous approved output or create a new processing revision.

**Statute parser as built (M4 phase 1, `lawphil-statute/1`, `statute_parser.py`):** walks the page's main `<blockquote>` up to the footer `<a class="id">`; `<cite>` elements (Lawphil watermarks such as `1avvphil.ñet`, `ℒαwρhi৷`) and scripts are removed; only `<br>` makes a line break (raw newlines are spaces, as in a browser), and malformed tags are read as a browser reads them. Units in page order: `caption` (Act heading, title, enacting clause), `heading` (centered BOOK/PART/TITLE/SUBTITLE/CHAPTER/ARTICLE + numeral; sets `title_path`), `section` (`Section N.` / `SEC. N.` / `Article N.` at block start, label kept as printed), `attestation` (from `Approved…` after the first section: signatories, legislative history) and `annex` (after an `ANNEX`/`APPENDIX`/`SCHEDULE` line in the attestation). Tables stay inside their section as tab-separated rows, keeping order. After "to read as follows" headings are kept as text and only the next own number (last + 1) starts a section. Lawphil occasionally glues a section into the previous paragraph (`… reasonable. SEC. 1145. …`, RA 10863); it is split only when its number is last + 1. A page without the content block, footer or `REPUBLIC ACT NO. N` heading raises `StatuteLayoutError` (`unknown_layout`). The approval date is the one printed with the heading, else the attestation's first date, else unknown. Tests: every fixture is lossless (all source text, whitespace aside, equals the units' text) and matches `tests/fixtures/lawphil_statutes/EXPECTED.md`.

## Second adapter: Supreme Court E-Library (2026-12-08, docs/SPEC-elibrary-fallback.md)
A fallback for Republic Acts that Lawphil does not have; Lawphil stays primary. Files under
`app/infrastructure/scrapers/elibrary/`:
- `url_policy.check_elibrary_url`: HTTPS, exact host `elibrary.judiciary.gov.ph`, no port, userinfo or query, path exactly
  `/thebookshelf/showdocs/2/<id>` (category 2 = Republic Acts; id digits without a leading zero). Applied to the registry
  `fallback_url` and to every redirect hop.
- `adapter.ElibraryScraper`: the same `ThrottledPageClient` as Lawphil (`url_check` and `source_name` are now
  parameters), with its own throttle (one request in flight, ≥ 1 s apart), the same timeout, retries, 20 MiB cap,
  5 redirects and User-Agent. Its cookie jar refuses every cookie (the site sets `ci_session` and `csrf_cookie_name`;
  document pages load without them).
- `statute_parser.ElibraryStatuteParser` (`elibrary-statute/1`): reads `div.single_content` into the same unit kinds as the
  Lawphil statute parser. The block-to-unit logic shared by both parsers lives in `scrapers/statute_units.py`
  (`build_units` with per-site `LabelPatterns`); the Lawphil parser's output is unchanged.
- Checks: coverage and fidelity use E-Library readers independent of the parser (`services/validation/elibrary_checks.py`);
  layout, identity, extraction, metadata and integrity are the shared checks.

Collection order (`CollectDocumentService`): fetch `target_url`; only if that answers `not_found`, the entry is a
`republic_act` and it has a `fallback_url`, fetch the E-Library page. Any other Lawphil failure (rate limit, 5xx, timeout,
bad redirect, size, content type) is reported as before and the E-Library is not contacted. A failing fallback reports the
E-Library's error and stores nothing. The version records `source_key = elibrary`. E-Library pages embed a per-visit
`csrf_test_name`, so their raw bytes differ on every fetch: when the newest version is an E-Library version with the same
parser version and text hash, already checked by the current validator, the result is `unchanged` and nothing is stored
(docs/08). The API and CLI each build and close both scrapers.
