import hashlib
import os
import tempfile
from pathlib import Path

from app.interfaces.raw_store import StoredArtifact


class RawStoreError(Exception):
    pass


class RawArtifactStore:
    """`RawStore` on the local disk: original page bytes, content-addressed as raw/<2 hex>/<64 hex>.html
    (docs/02, docs/04). Files are immutable: written once through a temp file + rename, never modified."""

    def __init__(self, raw_dir: Path) -> None:
        self._raw_dir = raw_dir

    def save(self, data: bytes) -> StoredArtifact:
        sha256 = hashlib.sha256(data).hexdigest()
        relative_path = f"{sha256[:2]}/{sha256}.html"
        path = self._raw_dir / relative_path
        if path.exists():
            if hashlib.sha256(path.read_bytes()).hexdigest() != sha256:
                raise RawStoreError(f"stored artifact {relative_path} does not match its hash")
            return StoredArtifact(sha256, relative_path, len(data))

        path.parent.mkdir(parents=True, exist_ok=True)
        # mkstemp creates the file readable by the current user only (docs/11).
        fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=".tmp-", suffix=".html")
        try:
            with os.fdopen(fd, "wb") as tmp:
                tmp.write(data)
                tmp.flush()
                os.fsync(tmp.fileno())
            os.replace(tmp_name, path)
        except BaseException:
            Path(tmp_name).unlink(missing_ok=True)
            raise
        return StoredArtifact(sha256, relative_path, len(data))

    def read(self, relative_path: str) -> bytes:
        root = self._raw_dir.resolve()
        path = (root / relative_path).resolve()
        if not path.is_relative_to(root):
            raise RawStoreError(f"path escapes the raw directory: {relative_path!r}")
        return path.read_bytes()
