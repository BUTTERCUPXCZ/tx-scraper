import hashlib
import stat

import pytest

from app.infrastructure.storage.raw_store import RawArtifactStore, RawStoreError

PAGE = b"<html>caf\xe9</html>"
SHA = hashlib.sha256(PAGE).hexdigest()


def test_saves_content_addressed_and_reads_back(tmp_path):
    store = RawArtifactStore(tmp_path / "raw")

    stored = store.save(PAGE)

    assert stored.sha256 == SHA
    assert stored.relative_path == f"{SHA[:2]}/{SHA}.html"
    assert stored.byte_size == len(PAGE)
    assert (tmp_path / "raw" / stored.relative_path).read_bytes() == PAGE
    assert store.read(stored.relative_path) == PAGE


def test_same_bytes_are_stored_once_and_no_temp_files_remain(tmp_path):
    store = RawArtifactStore(tmp_path / "raw")

    first = store.save(PAGE)
    second = store.save(PAGE)

    assert first == second
    assert [p.name for p in (tmp_path / "raw").rglob("*") if p.is_file()] == [f"{SHA}.html"]


def test_file_is_private_to_the_user(tmp_path):
    stored = RawArtifactStore(tmp_path / "raw").save(PAGE)

    mode = (tmp_path / "raw" / stored.relative_path).stat().st_mode
    assert mode & (stat.S_IRWXG | stat.S_IRWXO) == 0


def test_tampered_existing_file_is_detected(tmp_path):
    store = RawArtifactStore(tmp_path / "raw")
    stored = store.save(PAGE)
    (tmp_path / "raw" / stored.relative_path).write_bytes(b"changed")

    with pytest.raises(RawStoreError):
        store.save(PAGE)


def test_failed_write_leaves_no_partial_file(tmp_path, monkeypatch):
    store = RawArtifactStore(tmp_path / "raw")

    def boom(*_args):
        raise OSError("disk full")

    monkeypatch.setattr("app.infrastructure.storage.raw_store.os.replace", boom)
    with pytest.raises(OSError):
        store.save(PAGE)
    assert [p for p in (tmp_path / "raw").rglob("*") if p.is_file()] == []


@pytest.mark.parametrize("path", ["../outside.html", "/etc/passwd", "ab/../../x.html"])
def test_read_never_leaves_raw_dir(tmp_path, path):
    (tmp_path / "outside.html").write_bytes(b"secret")

    with pytest.raises(RawStoreError):
        RawArtifactStore(tmp_path / "raw").read(path)
