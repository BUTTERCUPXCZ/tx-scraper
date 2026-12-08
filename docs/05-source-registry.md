# Source registry
Primary source: Lawphil (`https://lawphil.net`). Fallback for Republic Acts only (2026-12-08): the Supreme Court E-Library (`https://elibrary.judiciary.gov.ph`), used for an Act only when Lawphil answers not found and the entry has a `fallback_url` (docs/SPEC-elibrary-fallback.md, docs/04). Target list set by the project owner on 2026-12-06: 37 Republic Acts and a list of Supreme Court decisions. Candidate URLs follow the Lawphil naming convention and are **not live-verified**; the years of the 14 Acts added on 2026-12-06 are also unverified. Confirm HTTP response, exact identity, full title and applicability before approval. Lawphil shows each Act as originally enacted; amendments are separate documents. This is not an exhaustive or consolidated legal corpus.

## Acts
Paths below are relative to `https://lawphil.net/statutes/repacts/`.

| Priority | Category | Act | Topic | Candidate URL path |
|---|---|---|---|---|
| P0 | core_customs | RA 10863 | Customs Modernization and Tariff Act (CMTA) | ra2016/ra_10863_2016.html |
| P0 | core_customs | RA 9280 | Customs Brokers Act of 2004 | ra2004/ra_9280_2004.html |
| P0 | core_customs | RA 9853 | Amendment to the Customs Brokers Act | ra2009/ra_9853_2009.html |
| P0 | core_customs | RA 8424 | National Internal Revenue Code | ra1997/ra_8424_1997.html |
| P0 | core_customs | RA 10963 | TRAIN Law | ra2017/ra_10963_2017.html |
| P1 | trade_taxation | RA 11534 | CREATE Act | ra2021/ra_11534_2021.html |
| P1 | trade_taxation | RA 12066 | CREATE MORE Act | ra2024/ra_12066_2024.html |
| P1 | trade_taxation | RA 10697 | Strategic Trade Management Act | ra2015/ra_10697_2015.html |
| P1 | trade_taxation | RA 8800 | Safeguard Measures Act | ra2000/ra_8800_2000.html |
| P1 | trade_taxation | RA 8752 | Anti-Dumping Act | ra1999/ra_8752_1999.html |
| P1 | trade_taxation | RA 8751 | Countervailing Duty Act | ra1999/ra_8751_1999.html |
| P1 | trade_taxation | RA 11976 | Ease of Paying Taxes Act | ra2024/ra_11976_2024.html |
| P1 | trade_taxation | RA 12022 | Anti-Agricultural Economic Sabotage Act | ra2024/ra_12022_2024.html |
| P2 | agri_import_export | RA 8178 | Agricultural Tariffication Act | ra1996/ra_8178_1996.html |
| P2 | agri_import_export | RA 11203 | Rice Tariffication Law | ra2019/ra_11203_2019.html |
| P2 | agri_import_export | RA 12078 | Amendment to Agricultural Tariffication Act | ra2024/ra_12078_2024.html |
| P2 | agri_import_export | RA 10611 | Food Safety Act | ra2013/ra_10611_2013.html |
| P2 | agri_import_export | RA 8550 | Philippine Fisheries Code | ra1998/ra_8550_1998.html |
| P2 | agri_import_export | RA 10654 | Amendment to Philippine Fisheries Code | ra2015/ra_10654_2015.html |
| P2 | agri_import_export | RA 9296 | Meat Inspection Code | ra2004/ra_9296_2004.html |
| P2 | agri_import_export | RA 10536 | Amendment to Meat Inspection Code | ra2013/ra_10536_2013.html |
| P2 | regulated_commodities | RA 9711 | Food and Drug Administration Act | ra2009/ra_9711_2009.html |
| P2 | regulated_commodities | RA 3720 | Food, Drug, and Cosmetic Act | ra1963/ra_3720_1963.html |
| P2 | regulated_commodities | RA 6969 | Toxic Substances and Hazardous and Nuclear Wastes Control Act | ra1990/ra_6969_1990.html |
| P2 | regulated_commodities | RA 9147 | Wildlife Resources Conservation and Protection Act | ra2001/ra_9147_2001.html |
| P2 | regulated_commodities | RA 7394 | Consumer Act of the Philippines | ra1992/ra_7394_1992.html |
| P2 | regulated_commodities | RA 8293 | Intellectual Property Code | ra1997/ra_8293_1997.html |
| P2 | regulated_commodities | RA 10372 | Amendment to Intellectual Property Code | ra2013/ra_10372_2013.html |
| P2 | regulated_commodities | RA 9165 | Comprehensive Dangerous Drugs Act | ra2002/ra_9165_2002.html |
| P2 | regulated_commodities | RA 11900 | Vaporized Nicotine and Non-Nicotine Products Regulation Act | ra2022/ra_11900_2022.html |
| P2 | export_ecozones | RA 7844 | Export Development Act | ra1994/ra_7844_1994.html |
| P2 | export_ecozones | RA 7916 | Special Economic Zone Act | ra1995/ra_7916_1995.html |
| P2 | export_ecozones | RA 8748 | Amendment to Special Economic Zone Act | ra1999/ra_8748_1999.html |
| P2 | export_ecozones | RA 7227 | Bases Conversion and Development Act | ra1992/ra_7227_1992.html |
| P2 | export_ecozones | RA 9400 | Amendment to Bases Conversion and Development Act | ra2007/ra_9400_2007.html |
| P2 | export_ecozones | RA 7042 | Foreign Investments Act | ra1991/ra_7042_1991.html |
| P2 | export_ecozones | RA 11647 | Amendment to Foreign Investments Act | ra2022/ra_11647_2022.html |

## Decisions
Supreme Court decisions on Lawphil, path pattern `/judjuris/juri{year}/{mon}{year}/gr_{number}_{year}.html`. The registry holds only the G.R. numbers supplied by the project owner (list pending); no catalog download, crawling or E-Library fallback for decisions (the fallback is for Acts only). Each entry: identifier (`G.R. No. 180046`), decision year, target URL, priority and one of the 5 categories (the topic the decision bears on). A number Lawphil does not have is marked failed with `not_found`.

## Amendment links
Curated by hand in `configs/amendment_links.json` and seeded into `registry_links` (docs/06) with `verified = false` until a reviewer confirms against the source text. No automatic detection; no consolidated text. Candidate links (unverified):

| Act | Relationship | Target |
|---|---|---|
| RA 9853 | amends | RA 9280 |
| RA 10963, RA 11534, RA 11976 | amends | RA 8424 |
| RA 12066 | amends | RA 8424, RA 11534 |
| RA 11203 | amends | RA 8178 |
| RA 12078 | amends | RA 8178, RA 11203 |
| RA 10654 | amends | RA 8550 |
| RA 10536 | amends | RA 9296 |
| RA 9711 | amends | RA 3720 |
| RA 10372 | amends | RA 8293 |
| RA 8748 | amends | RA 7916 |
| RA 9400 | amends | RA 7227 |
| RA 11647 | amends | RA 7042 |

## Registry contract
JSON seed fields: source_key, jurisdiction, document_type (`republic_act` or `decision`), identifier, year, category, expected_title (optional), target_url, fallback_url (optional), priority, enabled. `source_key` is always `lawphil` (the E-Library is never a primary source). `fallback_url` must pass the E-Library URL policy, is allowed only on `republic_act` entries and needs the `elibrary` source in the seed's `sources`. Like every field of an existing entry, reseeding never changes it; set it on the Sources page or with `PATCH /registry/{id}`. No Act has one in `configs/law_registry.json` today: all 37 are on Lawphil. Category is one of `core_customs`, `trade_taxation`, `agri_import_export`, `regulated_commodities`, `export_ecozones`. Unique identity is jurisdiction + document_type + identifier; URL may change without changing identity. Seed idempotently; preserve user overrides. Strip tracking parameters, not meaningful query parameters. Validate HTTPS, exact host `lawphil.net` and path prefix `/statutes/repacts/` or `/judjuris/`. A mismatched identifier is a hard failure.
## Expansion
Supreme Court elibrary.judiciary.gov.ph is the fallback for Acts (above). BOC customs.gov.ph, Tariff Commission tariffcommission.gov.ph, FDA fda.gov.ph and DOF dof.gov.ph are future sources. Each requires its own verified index, access policy and adapter. No open-ended crawling in MVP. Track coverage against enabled registry entries, not all Philippine legislation or jurisprudence.
