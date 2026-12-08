from dataclasses import dataclass


@dataclass(frozen=True)
class CollectionResult:
    status: str  # "collected", "unchanged" or "quarantined"
    registry_id: int
    document_id: int
    version_id: int
    raw_sha256: str
    failed_checks: tuple[str, ...] = ()  # keys of the blocking checks that failed (quarantined only)
    source_key: str = "lawphil"  # the site the page came from: "elibrary" when the fallback was used
