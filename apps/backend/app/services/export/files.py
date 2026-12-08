"""Builds export records and writes the files of one export (docs/10). Pure with respect to the database: it gets a
snapshot and a directory. Text is written exactly as stored; nothing is generated or rewritten."""
import hashlib
import json
import re
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from app.repositories.exports import VersionSnapshot

SCHEMA_VERSION = "1.2"  # 1.2: source_key on records and documents, manifest sources (E-Library fallback)
LEGAL_WARNING = (
    "review_status 'approved' means a reviewer confirmed the extracted text matches the source page. It is not a legal "
    "certification. legal_status is 'unknown' unless a reviewer recorded it with evidence; verify current applicability "
    "with official sources."
)


def natural_key(identifier: str) -> list:
    """'RA 3720' before 'RA 10863': digit runs compare as numbers. Deterministic for equal inputs."""
    return [int(part) if part.isdigit() else part for part in re.split(r"(\d+)", identifier)]


def ordered(snapshots: Sequence[VersionSnapshot]) -> list[VersionSnapshot]:
    return sorted(snapshots, key=lambda s: (s.entry.document_type, natural_key(s.entry.identifier), s.version.id))


def document_metadata(s: VersionSnapshot) -> dict:
    meta = {
        "document_id": str(s.document.id), "version_id": str(s.version.id), "document_type": s.entry.document_type,
        "identifier": s.entry.identifier, "short_name": s.entry.short_name, "year": s.entry.year,
        "category": s.entry.category, "priority": s.entry.priority, "title": s.document.title,
        "source_key": s.version.source_key, "source_url": s.version.source_url, "raw_sha256": s.raw.sha256, "fetched_at": _iso(s.version.fetched_at),
        "issued_date": _iso(s.version.issued_date), "effective_date": _iso(s.version.effective_date),
        "parser_version": s.version.parser_version, "content_hash": s.version.content_hash,
        "legal_status": s.legal.status if s.legal else "unknown",
        "legal_status_evidence": s.legal.evidence if s.legal else None,
        "legal_status_evidence_url": s.legal.evidence_url if s.legal else None,
        "quality_status": "pass",
        "checks_needing_review": sorted(c.check_key for c in s.checks if c.severity == "review" and c.outcome != "pass"),
        "review_status": s.review.decision, "reviewer_label": s.review.reviewer_label,
        "review_reason": s.review.reason, "reviewed_at": _iso(s.review.reviewed_at), "review_method": s.review.method,
    }
    if s.entry.document_type == "decision":
        structure = next((c.evidence_json for c in s.checks if c.check_key == "decision_structure"), {})
        # Decision date is issued_date; ponente is parsed but not stored by collection yet, so it stays null.
        meta |= {"decision_date": meta["issued_date"], "decision_kind": structure.get("doc_type"), "ponente": None}
    return meta


def records(s: VersionSnapshot) -> list[dict]:
    meta = document_metadata(s)
    shared = {k: meta[k] for k in (
        "document_id", "version_id", "document_type", "identifier", "short_name", "category", "priority", "source_key", "source_url", "raw_sha256",
        "fetched_at", "effective_date", "legal_status", "quality_status", "review_status",
    )}
    return [
        {
            "schema_version": SCHEMA_VERSION, **{k: shared[k] for k in ("document_id", "version_id", "document_type",
                                                                        "identifier", "short_name", "category", "priority")},
            "block_type": section.block_type, "section_label": section.section_label, "ordinal": section.ordinal,
            "heading": section.heading, "content": section.content,
            **{k: shared[k] for k in ("source_key", "source_url", "raw_sha256", "fetched_at", "effective_date", "legal_status",
                                      "quality_status", "review_status")},
            # Beyond the docs/10 example keys, as its text requires: hierarchy, locator, parser and review metadata.
            "title_path": section.title_path, "locator": section.locator_json, "parser_version": meta["parser_version"],
            "reviewer_label": meta["reviewer_label"], "reviewed_at": meta["reviewed_at"], "review_method": meta["review_method"],
        }
        for section in s.sections
    ]


def markdown(s: VersionSnapshot) -> str:
    """One version: metadata, then every block in order with its exact stored text (not Markdown-escaped)."""
    meta = document_metadata(s)
    lines = [f"# {s.entry.identifier}", ""]
    lines += [f"- {key}: {'' if value is None else value}" for key, value in meta.items() if key != "checks_needing_review"]
    lines += [f"- checks_needing_review: {', '.join(meta['checks_needing_review']) or 'none'}", "", f"> {LEGAL_WARNING}", ""]
    for section in s.sections:
        label = " ".join(p for p in (section.section_label, section.heading) if p)
        lines += [f"## [{section.ordinal}] {section.block_type}{': ' + label if label else ''}", "", section.content, ""]
    return "\n".join(lines)


def markdown_name(s: VersionSnapshot) -> str:
    slug = re.sub(r"[^A-Za-z0-9]+", "-", s.entry.identifier).strip("-").lower()
    return f"{slug}-v{s.version.id}.md"  # version id keeps names unique; slug has no path characters


def write_export(directory: Path, fmt: str, snapshots: Sequence[VersionSnapshot], links: list[dict],
                 export_id: str, created_at: datetime) -> dict:
    """Writes the format's files, links.json and manifest.json into `directory` (which must be new and empty)."""
    snapshots = ordered(snapshots)
    all_records = [r for s in snapshots for r in records(s)]
    files: dict[str, bytes] = {}
    if fmt == "jsonl":
        files["records.jsonl"] = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in all_records).encode()
    elif fmt == "json":
        files["records.json"] = (json.dumps(all_records, ensure_ascii=False, indent=2) + "\n").encode()
    else:
        for s in snapshots:
            files[f"markdown/{markdown_name(s)}"] = markdown(s).encode()
    files["links.json"] = (json.dumps(links, ensure_ascii=False, indent=2) + "\n").encode()
    for name, data in files.items():
        path = directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    manifest = {
        "schema_version": SCHEMA_VERSION, "export_id": export_id, "created_at": _iso(created_at), "format": fmt,
        "version_ids": [s.version.id for s in snapshots],
        "record_counts": {"documents": len(snapshots), "records": len(all_records), "links": len(links)},
        "sources": sorted({s.version.source_key for s in snapshots}),
        "files": [{"name": n, "bytes": len(d), "sha256": hashlib.sha256(d).hexdigest()} for n, d in sorted(files.items())],
        "documents": [document_metadata(s) for s in snapshots],
        "legal_status_warning": LEGAL_WARNING,
    }
    (directory / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


def _iso(value) -> str | None:
    return value.isoformat() if value is not None else None
