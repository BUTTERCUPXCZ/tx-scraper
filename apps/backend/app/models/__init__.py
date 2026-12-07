"""SQLAlchemy persistence entities. Importing this package registers every table on Base.metadata."""
from app.models.base import Base
from app.models.documents import Document, DocumentSection, DocumentVersion, RawArtifact, ValidationResult
from app.models.exports import ExportRecord
from app.models.jobs import ScrapingJob, ScrapingJobItem
from app.models.registry import LawRegistry, RegistryLink, Source
from app.models.reviews import DocumentReview, LegalStatusRecord

__all__ = ["Base", "Document", "DocumentReview", "DocumentSection", "DocumentVersion", "ExportRecord", "LawRegistry", "LegalStatusRecord", "RawArtifact", "RegistryLink", "ScrapingJob", "ScrapingJobItem", "Source", "ValidationResult"]
