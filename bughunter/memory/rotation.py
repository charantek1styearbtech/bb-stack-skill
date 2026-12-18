"""
Size-based JSONL rotation for hunt memory files.

Append-only logs (audit.jsonl, patterns.jsonl, journal.jsonl) grow without bound
on active hunters. This module rotates them at a configurable size cap, keeping
N backups (file.1, file.2, ...) and dropping the oldest.

Rotation is performed under fcntl.LOCK_EX to be safe with concurrent writers.
"""

try:  # POSIX — re-export the real thing, byte for byte.
    import fcntl
except ImportError:  # Windows — msvcrt-based shim (see memory/_filelock.py)
    import importlib.util as _ilu
    import os as _os
    _spec = _ilu.spec_from_file_location(
        "_bughunter_filelock",
        _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "_filelock.py"),
    )
    _mod = _ilu.module_from_spec(_spec)
    _spec.loader.exec_module(_mod)
    fcntl = _mod.fcntl
    lock_fd_for = _mod.lock_fd_for
else:  # POSIX
    from _bootstrap import sibling  # noqa: E402

    lock_fd_for = sibling("_filelock").lock_fd_for
import os
from pathlib import Path

DEFAULT_MAX_BYTES = 10 * 1024 * 1024  # 10 MB
DEFAULT_KEEP = 3

# Paths whose rotation lock this process currently holds. Lets a writer that
# already holds the lock call `rotate_if_needed()` without deadlocking on a
# second acquisition of the same lock.
_HELD_LOCKS: set[str] = set()


def _is_windows_sharing_violation(exc: OSError) -> bool:
    """True when the error is Windows' "file is in use by another process".

    WinError 32 (ERROR_SHARING_VIOLATION) and WinError 33 (ERROR_LOCK_VIOLATION)
    both mean another process has the file open. On Windows a file that any
    process has open cannot be renamed, so this is expected during concurrent
    writes — not a real error.
    """
    winerror = getattr(exc, "winerror", None)
    if winerror in (32, 33):
        return True
    # errno.EACCES / EPERM also surface for the same condition on some paths.
    return os.name == "nt" and getattr(exc, "errno", None) in (13, 1)


def needs_rotation(path: Path, max_bytes: int) -> bool:
    """Return True if the file exists and exceeds max_bytes."""
    try:
        return path.stat().st_size >= max_bytes
    except FileNotFoundError:
        return False


def rotate(path: Path, keep: int = DEFAULT_KEEP) -> int:
    """Rotate ``path`` → ``path.1``, shifting older backups up by one.

    The oldest backup beyond ``keep`` is dropped. If ``path`` does not exist,
    this is a no-op. Returns the number of files rotated (including the drop).

    Caller should hold an exclusive lock on ``path`` (or a sibling) to avoid
    racing with concurrent writers.
    """
    if not path.exists():
        return 0

    # Drop the oldest: path.{keep} is removed if present
    oldest = path.with_suffix(path.suffix + f".{keep}")
    if oldest.exists():
        try:
            oldest.unlink()
        except OSError as e:
            raise OSError(f"Failed to remove oldest backup {oldest}: {e}") from e

    # Shift path.{i} → path.{i+1} for i from keep-1 down to 1
    for i in range(keep - 1, 0, -1):
        src = path.with_suffix(path.suffix + f".{i}")
        dst = path.with_suffix(path.suffix + f".{i + 1}")
        if src.exists():
            try:
                os.replace(str(src), str(dst))
            except OSError as e:
                # Another process may hold a backup open (Windows). Skipping
                # the shift keeps the rotation going; the backup is rewritten
                # on the next rotation.
                if _is_windows_sharing_violation(e):
                    continue
                raise OSError(f"Failed to shift backup {src} → {dst}: {e}") from e

    # Move the live file to .1
    first_backup = path.with_suffix(path.suffix + ".1")
    try:
        os.replace(str(path), str(first_backup))
    except OSError as e:
        # On Windows a file that ANY process has open cannot be renamed
        # (WinError 32). A concurrent writer may legitimately hold it open.
        # Rotation is housekeeping, not correctness: skipping it leaves the
        # file over cap until the next append, which is far better than
        # failing the append and losing the record.
        if _is_windows_sharing_violation(e):
            return 0
        raise OSError(f"Failed to rotate {path} → {first_backup}: {e}") from e
    return 1


def rotate_if_needed(
    path: Path,
    max_bytes: int = DEFAULT_MAX_BYTES,
    keep: int = DEFAULT_KEEP,
) -> bool:
    """Rotate ``path`` under an exclusive lock if it exceeds ``max_bytes``.

    Returns True if a rotation happened. This is safe to call from multiple
    processes — the second process to acquire the lock will observe the
    rotated file and become a no-op.

    Re-entrant: a caller that already holds the lock for this path (the
    journal/audit/pattern writers take it so the rotation and the append
    cannot race on Windows, where `os.replace()` fails if the live file is
    open elsewhere) must not deadlock on a second acquisition.
    """
    if not needs_rotation(path, max_bytes):
        return False

    # Acquire a lock to serialize the rotation, independent of the writer's
    # append fd. On POSIX the lock is taken on the live file; on Windows it is
    # taken on a sidecar lock file, because a Windows byte-range lock on the
    # data file would block concurrent readers (POSIX flock does not).
    # 0o600: these memory files may hold secret-bearing recon data.
    key = str(path)
    if key in _HELD_LOCKS:
        # The caller already holds this path's lock.
        if not needs_rotation(path, max_bytes):
            return False
        rotate(path, keep=keep)
        return True

    fd = lock_fd_for(path)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        _HELD_LOCKS.add(key)
        try:
            # Re-check size under lock — another process may have rotated already.
            if not needs_rotation(path, max_bytes):
                return False
            rotate(path, keep=keep)
            return True
        finally:
            _HELD_LOCKS.discard(key)
    finally:
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)


def list_backups(path: Path, keep: int = DEFAULT_KEEP) -> list[Path]:
    """Return existing backup paths for ``path``, ordered .1 → .keep."""
    out = []
    for i in range(1, keep + 1):
        bp = path.with_suffix(path.suffix + f".{i}")
        if bp.exists():
            out.append(bp)
    return out


def total_bytes(path: Path, keep: int = DEFAULT_KEEP) -> int:
    """Total bytes used by the live file plus all backups."""
    total = 0
    if path.exists():
        total += path.stat().st_size
    for bp in list_backups(path, keep=keep):
        total += bp.stat().st_size
    return total


def purge_backups(path: Path, keep: int = DEFAULT_KEEP) -> int:
    """Delete all backups for ``path``. Returns the number of files removed."""
    removed = 0
    for bp in list_backups(path, keep=keep):
        bp.unlink()
        removed += 1
    return removed
