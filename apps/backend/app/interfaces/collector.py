from typing import Protocol

from app.dto.collection import CollectionResult


class DocumentCollector(Protocol):
    async def collect(self, registry_id: int) -> CollectionResult:
        """Collect one registry entry; raises CollectionError with a safe code when it cannot."""
        ...
