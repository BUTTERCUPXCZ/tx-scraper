from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class StoredArtifact:
    sha256: str
    relative_path: str  # relative to the raw directory
    byte_size: int


class RawStore(Protocol):
    def save(self, data: bytes) -> StoredArtifact:
        """Store original bytes immutably; same bytes are stored once."""
        ...

    def read(self, relative_path: str) -> bytes: ...
