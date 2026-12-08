"""The export file rules on hand-made snapshots: exact text, ordering, safe names (docs/10)."""
import json
from datetime import UTC, datetime
from types import SimpleNamespace as NS

from app.services.export.files import document_metadata, markdown, markdown_name, ordered, records, write_export

WHEN = datetime(2026, 12, 6, 10, 0, tzinfo=UTC)


def snapshot(identifier, document_type="republic_act", version_id=1, contents=("text",), source_key="lawphil"):
    sections = [NS(ordinal=i + 1, block_type="section", section_label=None, heading=None, content=c, title_path=[],
                   locator_json={}) for i, c in enumerate(contents)]
    return NS(
        version=NS(id=version_id, source_key=source_key, source_url="https://lawphil.net/x.html", fetched_at=WHEN, issued_date=None,
                   effective_date=None, parser_version="p/1", content_hash="c" * 64),
        document=NS(id=version_id, title="T"), raw=NS(sha256="a" * 64), sections=sections, checks=[], legal=None,
        entry=NS(id=version_id, identifier=identifier, document_type=document_type, year=2000, category="core_customs",
                 short_name="Customs Modernization and Tariff Act (CMTA)", priority="P0"),
        review=NS(decision="approved", reviewer_label="M. Santos", reason=None, reviewed_at=WHEN, method="bulk"),
    )


def test_text_is_exported_byte_for_byte():
    awkward = "  SEC. 1. Title –\n\n\t“quoted” ñ  \n"
    s = snapshot("RA 1", contents=(awkward, "# not a heading *not emphasis*"))
    assert [r["content"] for r in records(s)] == [awkward, "# not a heading *not emphasis*"]
    assert {r["review_method"] for r in records(s)} == {"bulk"}  # how it was approved travels with every chunk
    assert awkward in markdown(s)


def test_order_is_type_then_natural_identifier_then_version():
    shuffled = [snapshot("RA 10863", version_id=5), snapshot("ZZ 1", "decision", 9), snapshot("RA 3720", version_id=2),
                snapshot("RA 3720", version_id=1)]
    assert [(s.entry.identifier, s.version.id) for s in ordered(shuffled)] == [
        ("ZZ 1", 9), ("RA 3720", 1), ("RA 3720", 2), ("RA 10863", 5),
    ]


def test_markdown_names_cannot_escape_the_folder():
    assert markdown_name(snapshot("../../etc/passwd", version_id=7)) == "etc-passwd-v7.md"
    assert markdown_name(snapshot("G.R. No. 180046", "decision", 3)) == "g-r-no-180046-v3.md"


def test_written_json_is_utf8_without_escapes(tmp_path):
    write_export(tmp_path, "jsonl", [snapshot("RA 1", contents=("ñ “x”",))], [], "e" * 32, WHEN)
    line = (tmp_path / "records.jsonl").read_bytes().decode("utf-8")
    assert "ñ “x”" in line and json.loads(line)["content"] == "ñ “x”"


# -- schema 1.2: the source of every version (docs/SPEC-elibrary-fallback.md, New behavior 7) --------------------

RECORD_KEYS_1_1 = [
    "schema_version", "document_id", "version_id", "document_type", "identifier", "short_name", "category", "priority",
    "block_type", "section_label", "ordinal", "heading", "content", "source_url", "raw_sha256", "fetched_at",
    "effective_date", "legal_status", "quality_status", "review_status", "title_path", "locator", "parser_version",
    "reviewer_label", "reviewed_at", "review_method",
]


def test_records_add_source_key_next_to_source_url_and_keep_every_other_key():
    (record,) = records(snapshot("RA 1", source_key="elibrary"))
    assert record["schema_version"] == "1.2" and record["source_key"] == "elibrary"
    keys = list(record)
    assert keys.index("source_key") == keys.index("source_url") - 1
    assert [k for k in keys if k != "source_key"] == RECORD_KEYS_1_1


def test_document_metadata_and_markdown_name_the_source():
    s = snapshot("RA 1", source_key="elibrary")
    assert document_metadata(s)["source_key"] == "elibrary"
    assert "- source_key: elibrary\n" in markdown(s)


def test_manifest_lists_each_source_used_once_in_order(tmp_path):
    mixed = [snapshot("RA 2", version_id=2, source_key="lawphil"), snapshot("RA 1", version_id=1, source_key="elibrary"),
             snapshot("RA 3", version_id=3, source_key="lawphil")]
    manifest = write_export(tmp_path, "jsonl", mixed, [], "e" * 32, WHEN)
    assert manifest["schema_version"] == "1.2"
    assert manifest["sources"] == ["elibrary", "lawphil"]
    assert [d["source_key"] for d in manifest["documents"]] == ["elibrary", "lawphil", "lawphil"]
