"""Portable file-locking shim.

`fcntl.flock` is POSIX-only. On Windows it raises ModuleNotFoundError, which
made six core modules (lead_board, rotation, hunt_journal, pattern_db,
audit_log, evidence) unimportable — including the lead board that Critical
Rule 6 depends on.

This module exposes the small subset of the fcntl API the toolkit uses:
    fcntl.flock(fd, LOCK_EX | LOCK_UN | LOCK_SH) and the LOCK_* constants.

On POSIX it re-exports the real fcntl module unchanged.

Windows: locks are taken on a SEPARATE lock file
-----------------------------------------------
`msvcrt.locking()` takes a MANDATORY byte-range lock: while it is held, *any*
other attempt to open the same file — even just to read it — fails with
`PermissionError`. POSIX `fcntl.flock()` is ADVISORY: it stops other
lockers, but plain readers are unaffected.

That difference is not academic. `evidence.py` opens its JSONL log, takes the
lock, and then re-reads the same file to compute the hash-chain tail. With
the lock taken on the data file itself, that read raises PermissionError on
Windows and every evidence write fails.

So on Windows the lock is taken on a sidecar `<file>.lock` file instead. The
data file is never locked, so readers always work, and writers still
serialise against each other.

Use `lock_fd_for(path)` to obtain the descriptor to pass to `flock()`:

    fd = lock_fd_for(path)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        ...
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)

On POSIX this returns a descriptor on the data file itself, matching
upstream behaviour exactly; on Windows it returns a descriptor on the
sidecar lock file.
"""
from __future__ import annotations

import os

try:  # POSIX — re-export the real thing, byte for byte.
    import fcntl  # type: ignore  # noqa: F401
except ImportError:  # Windows
    import msvcrt  # type: ignore

    class fcntl:  # type: ignore[no-redef]
        """Minimal Windows stand-in for the fcntl module."""

        LOCK_EX = 1
        LOCK_UN = 2
        LOCK_SH = 3

        @staticmethod
        def flock(fd: int, operation: int) -> None:
            """Take or release an exclusive lock on ``fd``.

            The descriptor must be a writable descriptor on the file that
            should be locked (see `lock_fd_for`).
            """
            if operation == fcntl.LOCK_UN:
                try:
                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
                except OSError:
                    pass
                return

            try:
                os.lseek(fd, 0, os.SEEK_SET)
                mode = msvcrt.LK_LOCK if operation == fcntl.LOCK_EX else msvcrt.LK_RLCK
                msvcrt.locking(fd, mode, 1)
            except OSError:
                pass


def lock_fd_for(path: str | os.PathLike[str]) -> int:
    """Return a descriptor suitable for passing to `fcntl.flock()`.

    On POSIX this is a descriptor on `path` itself (upstream behaviour). On
    Windows it is a descriptor on a sidecar `<path>.lock` file, because a
    Windows byte-range lock on the data file would block concurrent readers
    (POSIX flock does not).

    The caller owns the returned descriptor and must close it.
    """
    path = os.fspath(path)
    if os.name != "nt":
        return os.open(path, os.O_RDWR | os.O_CREAT, 0o600)

    lock_path = path + ".lock"
    try:
        os.makedirs(os.path.dirname(lock_path) or ".", exist_ok=True)
    except OSError:
        pass
    return os.open(lock_path, os.O_RDWR | os.O_CREAT, 0o600)
