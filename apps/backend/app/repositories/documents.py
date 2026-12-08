from collections.abc import Sequence
from datetime import date, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.dto.document_blocks import Block
from app.dto.validation import CheckResult
from app.interfaces.raw_store import StoredArtifact
from app.models import Document, DocumentSection, DocumentVersion, RawArtifact, ValidationResult
from app.models.vocabulary import SOURCE_KEYS
from app.repositories.check_runs import newest_run


class DocumentRepository:
    """Documents, raw artifact rows, versions and their blocks. Runs inside the caller's transaction; never
    commits. Versions and their blocks are only ever inserted (docs/06: immutable)."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def raw_artifact_id(self, stored: StoredArtifact, content_type: str) -> int:
        existing = self._session.scalar(select(RawArtifact.id).where(RawArtifact.sha256 == stored.sha256))
        if existing is not None:
            return existing
        row = RawArtifact(
            sha256=stored.sha256, relative_path=stored.relative_path, byte_size=stored.byte_size, content_type=content_type
        )
        self._session.add(row)
        self._session.flush()
        return row.id

    def document_for(self, registry_id: int, title: str | None) -> Document:
        document = self._session.scalar(select(Document).where(Document.registry_id == registry_id))
        if document is None:
            document = Document(registry_id=registry_id, title=title)
            self._session.add(document)
            self._session.flush()
        return document

    def version_id(self, document_id: int, raw_artifact_id: int, parser_version: str) -> int | None:
        return self._session.scalar(
            select(DocumentVersion.id).where(
                DocumentVersion.document_id == document_id,
                DocumentVersion.raw_artifact_id == raw_artifact_id,
                DocumentVersion.parser_version == parser_version,
            )
        )

    def newest_version(self, registry_id: int) -> DocumentVersion | None:
        return self._session.scalar(
            select(DocumentVersion).join(Document, Document.id == DocumentVersion.document_id)
            .where(Document.registry_id == registry_id).order_by(DocumentVersion.id.desc()).limit(1)
        )

    def raw_sha256(self, raw_artifact_id: int) -> str:
        return self._session.scalar(select(RawArtifact.sha256).where(RawArtifact.id == raw_artifact_id))

    def add_version(
        self,
        document: Document,
        raw_artifact_id: int,
        parser_version: str,
        blocks: Sequence[Block],
        source_url: str,
        fetched_at: datetime,
        issued_date: date | None,
        content_hash: str,
        make_current: bool = True,
        source_key: str = "lawphil",
    ) -> int:
        if source_key not in SOURCE_KEYS:  # no DB CHECK on this column (migration 0008)
            raise ValueError(f"unknown source {source_key!r}")
        version = DocumentVersion(
            document_id=document.id,
            raw_artifact_id=raw_artifact_id,
            parser_version=parser_version,
            full_text="\n".join(block.content for block in blocks),
            source_url=source_url,
            source_key=source_key,
            fetched_at=fetched_at,
            issued_date=issued_date,
            content_hash=content_hash,
        )
        self._session.add(version)
        self._session.flush()
        self._session.add_all(
            DocumentSection(
                version_id=version.id,
                ordinal=ordinal,
                block_type=block.block_type,
                title_path=block.title_path,
                section_label=block.section_label,
                content=block.content,
                locator_json=block.locator,
            )
            for ordinal, block in enumerate(blocks, start=1)
        )
        if make_current:  # a quarantined version is kept for inspection but never becomes current (docs/08)
            # The version was just created for this document, so the docs/06 invariant holds by construction.
            document.current_version_id = version.id
        self._session.flush()
        return version.id

    def add_check_results(
        self, version_id: int, results: Sequence[CheckResult], validator_version: str, checked_at: datetime
    ) -> None:
        self._session.add_all(
            ValidationResult(
                version_id=version_id, check_key=r.check_key, severity=r.severity, outcome=r.outcome,
                evidence_json=r.evidence, validator_version=validator_version, checked_at=checked_at,
            )
            for r in results
        )
        self._session.flush()

    def failed_check_keys(self, version_id: int) -> tuple[str, ...]:
        """Blocking checks this version failed; empty means it is not quarantined."""
        return tuple(
            self._session.scalars(
                select(ValidationResult.check_key)
                .where(
                    ValidationResult.version_id == version_id,
                    ValidationResult.outcome == "fail",
                    ValidationResult.severity == "quarantine",
                    newest_run(),
                )
                .order_by(ValidationResult.id)
            )
        )

    def checked_by(self, version_id: int) -> str | None:
        """Validator version of the version's newest check run."""
        return self._session.scalar(
            select(ValidationResult.validator_version).where(ValidationResult.version_id == version_id)
            .order_by(ValidationResult.id.desc()).limit(1)
        )

    def make_current_if_newest(self, document: Document, version_id: int) -> bool:
        """After a re-check clears a quarantine: the version becomes current only if no newer version exists."""
        newest = self._session.scalar(select(func.max(DocumentVersion.id)).where(DocumentVersion.document_id == document.id))
        if newest != version_id:
            return False
        document.current_version_id = version_id
        self._session.flush()
        return True
