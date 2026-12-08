# E-Library Act fixtures: expected structure (spot-checked and approved by the project owner, 2026-12-08)

Downloaded once on 2026-12-08 (elibrary.judiciary.gov.ph has no robots.txt: HTTP 404) with a single `curl` request
(no redirect, no cookies sent; the response sets `ci_session`/`csrf_cookie_name`, which were not kept). The project's
E-Library adapter does not exist yet (Task 5), so this was not fetched through it. Hash and URL in `MANIFEST.txt`.
Served as `text/html` with no charset in the header; the page declares `UTF-8`. Original bytes, unmodified.

## How these numbers were made
Independently of any parser: the HTML between `<div class="single_content">` and `<!-- footer template -->`, split
at `<br>`, tags stripped, entities decoded, whitespace collapsed. A section is a label at the start of a piece, or
glued mid-piece after a sentence end (`.`, `;`, `:`). The label is `SECTION`/`SEC` with an optional `.` or `,`, then
the number, then `.` or `,`. Pieces that start with an opening quote would be quoted amendment text and are not
counted (none in RA 10863).

## Page layout
- Inside `div.single_content`: a "View printer friendly version" link, then the line
  `H. No. 5525 S. No. 2968; 112 OG No. 31, 4787 (August 1, 2016)` (bill numbers and Official Gazette citation; not
  on the Lawphil page).
- `<H2>` caption `[ REPUBLIC ACT NO. 10863, May 30, 2016 ]`, `<H3>` title
  `AN ACT MODERNIZING THE CUSTOMS AND TARIFF ADMINISTRATION`.
- One `<div align="JUSTIFY">` with the enacting clause, then the whole Act. Pieces are separated by `<br><br>`, not
  `<p>`. TITLE/CHAPTER headings are in `<center>` (50 of them). Section captions are in `<i>`.
- The signatures are in 2 `<table>`s, then "Approved: MAY 30 2016" and the President's signature in `<center>`.

## Gold expectations
| Act | Own sections | First | Last | Notes |
|---|---|---|---|---|
| RA 10863 (2016) | 315 | SECTION 100 | SEC. 1805 | Same numbers in the same order as the Lawphil fixture's independent count (`checks.independent_section_numbers`, 315). Numbering restarts per Title; 17 title jumps, no gaps inside a run. Only Section 100 is spelled `SECTION`; the rest use `SEC.` |

## Source slips a parser must handle (kept as printed, never corrected)
| Section | As printed | Slip |
|---|---|---|
| 405, 821, 1145 | `… consignees. SEC. 405. Liability …` | glued mid-piece, no `<br>` before it (Lawphil has slips at 405, 821, 1145, 1205) |
| 701 | `SEC. 701, Transaction Value System` | comma instead of period after the number |
| 1105 | `SEC, 1105. Implementing Rules …` | comma instead of period after `SEC` |
| 1802 | `SEC 1802. Saving Clause.` | no period after `SEC` |
| heading before 818 | `<center>CHAPTER4<br><br>STORES</center>` | no space between `CHAPTER` and `4` (Lawphil: `CHAPTER 4`); 61 headings on both sites |

## Cross-source comparison with the Lawphil fixture (RA 10863)
Checked by `tests/characterization/test_cross_source_ra10863.py`, both pages parsed by their own parser, compared with
all whitespace removed and the label word set aside (Lawphil `Section 101.`, E-Library `SEC. 101.`).
- Same Act number, title and date; the same 315 section numbers in the same order; the same 61 headings (`CHAPTER4` /
  `CHAPTER 4` differ only by a space); identical attestation.
- Caption: both end with the Act line, the title and the enacting clause. Before those, Lawphil has `Sixteenth
  Congress` / `Third Regular Session` / `Begun and held in Metro Manila, …`, and the E-Library has its bill and Official
  Gazette citation line.
- 306 of 315 section texts are identical. The 9 others differ by one printing slip each, on one site or the other.
  Neither site is treated as correct; each version keeps its own page's text.

| Section | Lawphil prints | E-Library prints | Slip on |
|---|---|---|---|
| 102 | `… with the Bureau; r (ee) Non-Vessel …` | `… with the Bureau; (ee) Non-Vessel …` | Lawphil (stray `r`) |
| 407 | `… Period of Filing. – As far …` | `… Period of Filing. . – As far …` | E-Library (double period) |
| 420 | `… Conditions for Examination. – Pursuant …` | `… Conditions for Examination.. – Pursuant …` | E-Library (double period) |
| 421 | `… to Examine the Imported Goods. – In …` | `… to Examine the Imported Goods., – In …` | E-Library (stray comma) |
| 439 | `… Express Shipment. – The Bureau …` | `… Express Shipment – The Bureau …` | E-Library (period missing) |
| 503 | `… Rules of Origin. – Pursuant …` | `… Rules of Origin.. – Pursuant …` | E-Library (double period) |
| 809 | `… Withdrawal of Goods from CBWs. – Imported …` | `… Withdrawal of Goods from CBWs. – – Imported …` | E-Library (double dash) |
| 1119 | `… Service of warrant to an unknown owner …` | `… Service of warrant to an. unknown owner …` | E-Library (stray period) |
| 1228 | `… international hest practices …` | `… international Best practices …` | Lawphil (`hest` for `best`) |
