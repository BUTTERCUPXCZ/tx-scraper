"""Exports of approved versions (docs/10): validate and record the request, write it off the request path, recover
interrupted ones at startup. Files appear under <data_dir>/exports/<export_id>/ only when complete."""
import logging
import re
import shutil
import uuid
from collections.abc import Sequence
from pathlib import Path

from sqlalchemy.orm import Session, sessionmaker

from app.dto.exports import ExportView
from app.exceptions.api import ApiError
from app.models import ExportRecord
from app.models.base import utc_now
from app.repositories.exports import ExportRepository, VersionSnapshot
from app.services.export.files import write_export

log = logging.getLogger(__name__)
TEMP_PREFIX = ".tmp-"
_EXPORT_DIR = re.compile(r"^[0-9a-f]{32}$")


class ExportRefused(Exception):
    """The selection stopped qualifying between start and write (e.g. a review changed)."""


class ExportService:
    def __init__(self, session_factory: sessionmaker[Session], exports_dir: Path) -> None:
        self._session_factory = session_factory
        self._exports_dir = exports_dir

    def start(self, version_ids: Sequence[int], fmt: str) -> str:
        ids = list(dict.fromkeys(version_ids))
        with self._session_factory.begin() as session:
            repo = ExportRepository(session)
            if repo.running():
                raise ApiError(409, "export_active", "an export is already being written; wait for it to finish")
            problems = _problems(ids, repo.snapshots(ids))
            if problems:
                raise ApiError(409, "export_not_allowed", "only approved versions that pass every blocking check can be "
                               "exported", {"versions": problems})
            export_id = uuid.uuid4().hex
            repo.add(ExportRecord(export_id=export_id, status="running", format=fmt, version_ids=ids))
        return export_id

    def run(self, export_id: str) -> None:
        """Writes the export. Called once per started export, off the event loop."""
        temp = self._exports_dir / f"{TEMP_PREFIX}{export_id}"
        try:
            with self._session_factory() as session:
                repo = ExportRepository(session)
                record = repo.get(export_id)
                snapshots = repo.snapshots(record.version_ids)
                problems = _problems(record.version_ids, snapshots)  # re-checked on the snapshot actually written
                if problems:
                    raise ExportRefused(f"selection changed after the export started: {problems}")
                registry_ids = [s.entry.id for s in snapshots]
                links = [
                    {"source": s, "target": t, "relationship": link.relationship, "origin": link.origin,
                     "verified": link.verified, "status": "verified" if link.verified else "unverified",
                     "reviewer_label": link.reviewer_label,
                     "reviewed_at": link.reviewed_at.isoformat() if link.reviewed_at else None}
                    for link, s, t in repo.links_between(registry_ids)
                ]
                fmt, created_at = record.format, record.created_at
                temp.mkdir(parents=True)
                manifest = write_export(temp, fmt, snapshots, links, export_id, created_at)
            temp.rename(self._exports_dir / export_id)  # same filesystem: the finished export appears at once
            with self._session_factory.begin() as session:
                record = ExportRepository(session).get(export_id)
                record.status, record.relative_path = "completed", f"exports/{export_id}"
                record.manifest_json, record.completed_at = manifest, utc_now()
        except Exception as exc:
            shutil.rmtree(temp, ignore_errors=True)
            log.exception("export %s failed", export_id)
            message = str(exc) if isinstance(exc, ExportRefused) else "unexpected error while writing; see the backend log"
            self._mark_failed(export_id, message)

    def recover(self) -> int:
        """Startup: exports left running were interrupted. Their partial files are removed; history says why."""
        with self._session_factory.begin() as session:
            interrupted = ExportRepository(session).running()
            for record in interrupted:
                record.status, record.error = "failed", "interrupted: the app stopped while writing this export"
            ids = [r.export_id for r in interrupted]
        if self._exports_dir.is_dir():
            for path in self._exports_dir.iterdir():
                if path.name.startswith(TEMP_PREFIX) or (path.name in ids and _EXPORT_DIR.match(path.name)):
                    shutil.rmtree(path, ignore_errors=True)
        return len(ids)

    def get(self, export_id: str) -> ExportView:
        with self._session_factory() as session:
            record = ExportRepository(session).get(export_id)
            if record is None:
                raise ApiError(404, "export_not_found", f"no export {export_id}")
            return _view(record)

    def page(self, limit: int, offset: int) -> tuple[list[ExportView], int]:
        with self._session_factory() as session:
            rows, total = ExportRepository(session).page(limit, offset)
            return [_view(r) for r in rows], total

    def _mark_failed(self, export_id: str, message: str) -> None:
        with self._session_factory.begin() as session:
            record = ExportRepository(session).get(export_id)
            record.status, record.error = "failed", message


def _problems(requested: Sequence[int], snapshots: Sequence[VersionSnapshot]) -> list[dict]:
    found = {s.version.id: s for s in snapshots}
    problems = []
    for version_id in requested:
        s = found.get(version_id)
        if s is None:
            problems.append({"version_id": version_id, "reason": "not_found"})
        elif any(c.severity == "quarantine" and c.outcome == "fail" for c in s.checks):
            problems.append({"version_id": version_id, "reason": "quarantined"})
        elif s.review is None or s.review.decision != "approved":
            problems.append({"version_id": version_id, "reason": "not_approved"})
    return problems


def _view(record: ExportRecord) -> ExportView:
    return ExportView(
        export_id=record.export_id, status=record.status, format=record.format, version_ids=record.version_ids,
        created_at=record.created_at, completed_at=record.completed_at, error=record.error,
        relative_path=record.relative_path, manifest=record.manifest_json,
    )
