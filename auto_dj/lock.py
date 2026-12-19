"""One job at a time: an OS file lock that is released automatically when its process dies."""
import os
import sys
from contextlib import contextmanager
from pathlib import Path


class JobRunning(Exception):
    """Another sync/prune/fix-art job holds the lock."""


# Windows byte-range locks are mandatory: lock a byte far past the pid text, so the file stays
# readable (for diagnostics) while locked. Locking beyond the end of a file is allowed.
_WIN_LOCK_OFFSET = 1 << 20


def _try_lock(fd: int) -> bool:
    if sys.platform == "win32":
        import msvcrt
        os.lseek(fd, _WIN_LOCK_OFFSET, os.SEEK_SET)
        try:
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            return True
        except OSError:
            return False
    import fcntl
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def _unlock(fd: int):
    if sys.platform == "win32":
        import msvcrt
        os.lseek(fd, _WIN_LOCK_OFFSET, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
    else:
        import fcntl
        fcntl.flock(fd, fcntl.LOCK_UN)


@contextmanager
def job_lock(path: Path):
    """Hold an exclusive lock on `path` for the duration of the block.

    Raises JobRunning if another live process holds it. A lock file left behind by a
    process that died is not locked at the OS level, so it is simply taken over.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o644)
    try:
        if not _try_lock(fd):
            raise JobRunning(f"Another auto-dj job is running (lock: {path})")
        os.ftruncate(fd, 0)
        os.lseek(fd, 0, os.SEEK_SET)
        os.write(fd, f"{os.getpid()}\n".encode())
        try:
            yield
        finally:
            _unlock(fd)
    finally:
        os.close(fd)
