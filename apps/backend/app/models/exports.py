"""Export history (docs/06, docs/10). The files live in <data_dir>/exports/<export_id>/; this row records what was
asked for and, once completed, the manifest. Marked completed only after the directory is in place."""
from datetime import datetime

from sqlalchemy import JSON, CheckConstraint, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAt, UtcDateTime
from app.models.vocabulary import EXPORT_FORMATS, EXPORT_STATUSES, one_of


class ExportRecord(CreatedAt, Base):
    __tablename__ = "export_history"
    __table_args__ = (
        CheckConstraint(one_of("status", EXPORT_STATUSES), name="status"),
        CheckConstraint(one_of("format", EXPORT_FORMATS), name="format"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    export_id: Mapped[str] = mapped_column(String(32), unique=True)  # uuid4 hex; also the directory name
    status: Mapped[str] = mapped_column(String(16), default="running", index=True)
    format: Mapped[str] = mapped_column(String(16))
    version_ids: Mapped[list[int]] = mapped_column(JSON)
    relative_path: Mapped[str | None] = mapped_column(Text)
    manifest_json: Mapped[dict | None] = mapped_column(JSON)
    error: Mapped[str | None] = mapped_column(Text)
    completed_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
