import fcntl  # shortcut: POSIX only (Linux first, docs/15); use msvcrt.locking when Windows packaging starts
import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


class RunnerBusyError(Exception):
    code = "runner_busy"


@contextmanager
def runner_lock(path: Path) -> Iterator[None]:
    """Exclusive, non-blocking lock held by whichever process runs jobs or recovery. The OS drops it when the
    process exits, crash included, so a held lock means a live runner and a free lock means stale `running` rows."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RunnerBusyError("another process is running a job; wait for it or cancel it") from exc
        yield
    finally:
        os.close(fd)  # closing the descriptor releases the lock
