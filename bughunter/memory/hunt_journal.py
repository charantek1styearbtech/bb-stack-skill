"""
Hunt journal — append-only research/finding events to journal.jsonl.

Restores a thin writer after HuntJournal was removed, so /remember and
validate hooks can persist schema-validated entries with rotation.
"""

from __future__ import annotations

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
import json
import os
from pathlib import Path

# Path-independent sibling loader: finds `_bootstrap.py` by FILE PATH so it
# resolves as a package (`import memory.audit_log`) AND as a script.
import importlib.util as _ilu, os as _os  # noqa: E402

_s = _ilu.spec_from_file_location(
    "_bughunter_mem_bootstrap",
    _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "_bootstrap.py"),
)
_b = _ilu.module_from_spec(_s)
_s.loader.exec_module(_b)
sibling = _b.sibling
rotation = sibling('rotation')
DEFAULT_KEEP = rotation.DEFAULT_KEEP
DEFAULT_MAX_BYTES = rotation.DEFAULT_MAX_BYTES
rotate_if_needed = rotation.rotate_if_needed
needs_rotation = rotation.needs_rotation
_HELD_LOCKS = rotation._HELD_LOCKS
schemas = sibling('schemas')
SchemaError = schemas.SchemaError
validate_journal_entry = schemas.validate_journal_entry


def _restrict(path, mode):
    """Make `path` owner-only.

    `os.open(..., 0o600)` sets the mode only at CREATION time, and Windows
    ignores it — the file keeps the default 0o666 (world-readable). These
    files hold recon URLs, request tokens and session cookies, so the mode
    is set explicitly instead. Best-effort: a filesystem that does not
    support POSIX modes (e.g. some Windows mounts) raises, and that is not
    worth failing a write over.
    """
    try:
        os.chmod(path, mode)
    except OSError:
        pass


class HuntJournal:
    """Append validated journal entries to a JSONL file."""

    def __init__(
        self,
        path: str | Path,
        max_bytes: int = DEFAULT_MAX_BYTES,
        keep_backups: int = DEFAULT_KEEP,
    ):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.max_bytes = max_bytes
        self.keep_backups = keep_backups


    def append(self, entry: dict) -> dict:
        """Validate and append one journal entry. Returns the validated entry."""
        validated = validate_journal_entry(entry)
        line = json.dumps(validated, ensure_ascii=False, separators=(",", ":"))

        # Rotation and append share ONE lock (the sidecar lock file). They must:
        # on Windows `os.replace()` fails with WinError 32 if another process
        # has the live file open, so rotating outside the append lock races
        # with concurrent writers and aborts the whole append.
        lock_fd = self._lock_fd()
        try:
            fcntl.flock(lock_fd, fcntl.LOCK_EX)
            _HELD_LOCKS.add(str(self.path))
            try:
                # Rotate BEFORE opening the data file: on Windows an open file
                # cannot be renamed, so `os.replace()` would fail against our
                # own handle. The size check is done here so the file is only
                # stat()ed once per append.
                if needs_rotation(self.path, self.max_bytes):
                    # Close our own handle first: on Windows an open file
                    # cannot be renamed, so the rotation would fail against it.
                    self._close_data_fd()
                    rotate_if_needed(
                        self.path, max_bytes=self.max_bytes, keep=self.keep_backups
                    )
                # Append through the cached descriptor: opening/closing the
                # file per append dominates the profile.
                os.write(
                    self._data_fd(), (line + "\n").encode("utf-8")
                )
            finally:
                _HELD_LOCKS.discard(str(self.path))
                fcntl.flock(lock_fd, fcntl.LOCK_UN)
        finally:
            pass  # the lock fd is cached on the instance, not closed here
        return validated

    def read_all(self) -> list[dict]:
        """Stream all journal entries (skips corrupt lines)."""
        if not self.path.exists():
            return []
        rows: list[dict] = []
        with open(self.path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
        return rows


    def _lock_fd(self) -> int:
        """The cached sidecar lock descriptor for this file.

        Opened once and reused: opening/closing it per append costs two extra
        syscalls per record, which is measurable on the 10k-entry path.
        """
        fd = getattr(self, "_lock_fd_cache", None)
        if fd is None:
            fd = lock_fd_for(self.path)
            self._lock_fd_cache = fd
        return fd


    def _data_fd(self) -> int:
        """The cached append-mode descriptor for the data file.

        Kept open between appends (opening/closing per record dominates the
        profile). It IS closed before a rotation, because on Windows an open
        file cannot be renamed — `os.replace()` would fail against our own
        handle.
        """
        fd = getattr(self, "_data_fd_cache", None)
        if fd is None:
            fd = os.open(
                str(self.path), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600
            )
            _restrict(self.path, 0o600)
            self._data_fd_cache = fd
        return fd

    def _close_data_fd(self) -> None:
        fd = getattr(self, "_data_fd_cache", None)
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass
            self._data_fd_cache = None


def default_journal_path(memory_dir: str | Path | None = None) -> Path:
    """Resolve journal.jsonl under a hunt-memory directory."""
    root = Path(memory_dir) if memory_dir else Path("hunt-memory")
    return root / "journal.jsonl"


__all__ = ["HuntJournal", "default_journal_path", "SchemaError"]
