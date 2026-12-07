# Product requirements
## Goal
A single-user desktop application that collects, inspects, validates and exports Philippine customs laws and related Supreme Court decisions from Lawphil for later TX Navigator ingestion.
## MVP
| ID | Requirement |
|---|---|
| F01 | Seed and edit a registry of 37 candidate Republic Acts in 5 categories, plus a user-supplied list of Supreme Court decisions (G.R. numbers) |
| F02 | Run individual or batch Lawphil collection using existing code (copied from CaseLens, see 04) |
| F03 | Persist job and item state; progress, cancellation and retry |
| F04 | Preserve raw HTML, provenance, hashes and extracted legal text |
| F05 | Extract without paraphrasing: for Acts, ordered titles, chapters, sections and subsections; for decisions, ordered caption, body, ruling, footnotes and separate opinions |
| F05a | Record manually curated amendment links between Acts (e.g. RA 10654 amends RA 8550), unverified until reviewed |
| F06 | Detect identity mismatch, incomplete extraction and duplicate content |
| F07 | Browse/search records and inspect raw versus extracted text |
| F08 | Review quality, record decisions and export approved versions |
| F09 | Export JSON, JSONL and Markdown with manifest |
| F10 | Persist data across application restarts |
## Later
Additional sources (BOC CAO/CMO/CMC, IRRs, SC E-Library, Tariff Commission), decision discovery beyond the user's G.R. list, cross-source comparison, automatic amendment detection, consolidated (as-amended) text and scheduled updates. Basic version preservation is required now to avoid destructive overwrites; legal interpretation is manual.
## Non-goals
No automatic legal certification, RAG, AI agents, embeddings, MCP, authentication accounts, hosted infrastructure or multi-user collaboration.
## User workflow
Open desktop → select registry entries → scrape → monitor job → inspect validation report → review document → export. Failed items remain inspectable and retryable. A new revision does not inherit approval.
