# Lawphil Act fixtures: expected structure (DRAFT — awaiting human spot-check)

Downloaded once on 2026-12-06 (lawphil.net has no robots.txt: HTTP 404), 1 request/s, through the project's
Lawphil adapter. Hashes and URLs in `MANIFEST.txt`. All pages declare `charset=windows-1252`.

## How these numbers were made
Independently of the statute parser: page text split at `<p` tags, tags stripped, entities decoded; a section
is a paragraph whose text starts with `Section N.` / `SEC. N.` / `Article N.` (RA 7394), plus `SEC. N.` found
mid-paragraph after a sentence end (Lawphil markup slips, see RA 10863). Paragraphs that start with an opening
quote (`"Section 27.`) are quoted amendment text and are not counted. Counts are "the Act's own sections".

## Gold expectations (large Acts, docs/12)
| Act | Own sections | First | Last | Notes |
|---|---|---|---|---|
| RA 10863 (2016) | 315 | Section 100 | Section 1805 | Numbering restarts per Title (100…121, 200…224, …, 1800…1805); 17 title jumps, no gaps inside a run. SEC. 405, 821, 1145, 1205 sit mid-paragraph in the HTML (missing `<p>`); they are real sections |
| RA 8424 (1997) | 8 + 292 | Section 1 (Act) / Section 1 (Code) | Section 8 (Act) / Section 292 (Code) | Page = Tax Reform Act's 8 sections, then the full NIRC of 1997 (Title I … ) Sections 1–292. Labels 1–8 repeat: distinguished by hierarchy, never merged. No "Approved:" line on the page |
| RA 8293 (1997) | 241 | Section 1 | Section 241 | Broken HTML: `<b>` opens in a chapter heading and closes after the next `Section N.`; 98 `<blockquote>` used for indentation, not quotation |
| RA 7394 (1992) | 173 | Article 1 | Article 173 | Unit is **Article**, not Section; TITLE → CHAPTER hierarchy |
| RA 9165 (2002) | 102 | Section 1 | Section 102 | Followed by signatories and annexed drug schedules (tables of substances) after Section 102 |

## Layout eras (docs/12)
| Act | Sections | Hierarchy | Particulars |
|---|---|---|---|
| RA 3720 (1963) | 1–34 | CHAPTER | Heading `REPUBLIC ACT No. 3720` without brackets/date; "Approved: June 22, 1963." |
| RA 6969 (1990) | 1–20 | none | 1 inner table |
| RA 8424 (1997) | see above | TITLE / CHAPTER (mixed case) | 11 inner tables (tax rate schedules) |
| RA 9165 (2002) | see above | ARTICLE / Part | 4 inner tables; page says "Approved: January 23, 2002" (kept as printed, not corrected) |
| RA 10863 (2016) | see above | TITLE → CHAPTER | Heading `[ REPUBLIC ACT NO. 10863, May 30, 2016 ]`; signatories block |
| RA 12066 (2024) | 1–35 | none | Amending Act: 24 "amended to read as follows"; quoted sections start with `"` (e.g. `"Section 27.`) and stay inside the amending section |

Every page: Lawphil chrome (header table, menu script, search box, footer "The Lawphil Project - Arellano Law
Foundation") and one `lawphi1` watermark inside the text: both stripped, legal wording never.

## Please spot-check against lawphil.net (tick when confirmed)
- [ ] RA 10863: last section is 1805; SEC. 1145 "Disposition of Goods Injurious to Public Health" exists
- [ ] RA 10863: Title I runs Section 100–121
- [ ] RA 8424: the page shows the Act's 8 sections, then the whole NIRC with Sections 1–292
- [ ] RA 8293: last section is 241 "Effectivity"
- [ ] RA 7394: last unit is Article 173 "Effectivity"
- [ ] RA 9165: last section is 102 "Effectivity", followed by the drug schedules
