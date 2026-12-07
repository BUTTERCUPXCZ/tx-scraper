"""Which stored check results count. Checks are re-run (appended) when a version is collected again by a newer
validator; earlier runs stay as history, and only each version's newest run decides its state."""
from sqlalchemy import ColumnElement, select
from sqlalchemy.orm import aliased

from app.models import ValidationResult


def newest_run() -> ColumnElement[bool]:
    """Rows from the version's newest run. A run is one validator_version: re-runs happen only when it changes."""
    newer = aliased(ValidationResult)
    latest = (
        select(newer.validator_version).where(newer.version_id == ValidationResult.version_id)
        .order_by(newer.id.desc()).limit(1).correlate(ValidationResult).scalar_subquery()
    )
    return ValidationResult.validator_version == latest
