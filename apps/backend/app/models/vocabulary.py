"""Closed value sets shared by validation (DTOs, services) and database CHECK constraints (docs/05–08)."""

DOCUMENT_TYPES = ("republic_act", "decision")
SOURCE_KEYS = ("lawphil", "elibrary")  # where a version's page came from; checked in code, not by a DB CHECK (0008)
CATEGORIES = ("core_customs", "trade_taxation", "agri_import_export", "regulated_commodities", "export_ecozones")
PRIORITIES = ("P0", "P1", "P2")
LINK_RELATIONSHIPS = ("amends", "repeals")
LEGAL_STATUSES = ("unknown", "active", "amended", "superseded", "repealed", "suspended", "draft")
BLOCK_TYPES = (
    "section", "annex", "table", "caption", "body", "ruling", "footnote", "opinion", "heading", "attestation",
)
JOB_STATUSES = ("queued", "running", "completed", "partial_failed", "failed", "cancelled", "interrupted")
CHECK_OUTCOMES = ("pass", "fail", "warn", "not_checked")
CHECK_SEVERITIES = ("quarantine", "review")  # what a failed check means for the version
EXPORT_FORMATS = ("jsonl", "json", "markdown")
EXPORT_STATUSES = ("running", "completed", "failed")
REVIEW_DECISIONS = ("approved", "rejected")  # no row = pending (docs/08)
ITEM_STATUSES = ("queued", "running", "collected", "unchanged", "quarantined", "failed", "cancelled", "interrupted")


def one_of(column: str, values: tuple[str, ...]) -> str:
    """SQL CHECK expression; values are module constants, never user input."""
    return f"{column} IN ({', '.join(repr(v) for v in values)})"
