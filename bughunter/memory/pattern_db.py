"""
Pattern database — successful techniques indexed by vuln class + tech stack.

Patterns are stored in a JSONL file, one entry per line.
Matching supports partial tech stack overlap for cross-target learning.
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
import json
import os
import sys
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
validate_pattern_entry = schemas.validate_pattern_entry
SchemaError = schemas.SchemaError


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


class PatternDB:
    """Read/write/match successful hunt patterns."""

    def __init__(
        self,
        path: str | Path,
        max_bytes: int = DEFAULT_MAX_BYTES,
        keep_backups: int = DEFAULT_KEEP,
    ):
        """
        Args:
            path: Path to the patterns.jsonl file. Parent dirs are created if needed.
            max_bytes: Rotate the file when it exceeds this size.
            keep_backups: Number of rotated backups to retain.
        """
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.max_bytes = max_bytes
        self.keep_backups = keep_backups
        # Dedup index of (target, vuln_class, technique) keys. Populated lazily
        # on first save() so re-opening an existing DB stays correct without
        # paying the read cost up-front. Cross-process dedup is best-effort:
        # two processes with independent instances can each pass the dedup
        # check before either writes. The cost is one wasted JSONL row.
        self._dedup_keys: set[tuple[str, str, str]] | None = None

    @staticmethod
    def _dedup_key(entry: dict) -> tuple[str, str, str]:
        return (entry.get("target", ""), entry.get("vuln_class", ""), entry.get("technique", ""))

    def _load_dedup_keys(self) -> set[tuple[str, str, str]]:
        """Build the dedup key set by streaming the file once.

        Skips corrupted lines silently — they cannot collide with a valid
        save, and ``read_all`` already warns about them.
        """
        keys: set[tuple[str, str, str]] = set()
        if not self.path.exists():
            return keys
        with open(self.path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    entry = json.loads(line)
                except json.JSONDecodeError:
                    continue
                keys.add(self._dedup_key(entry))
        return keys

    def save(self, entry: dict) -> bool:
        """Validate and save a pattern entry. Returns True if saved, False if duplicate.

        A duplicate is defined as same target + vuln_class + technique.
        """
        validated = validate_pattern_entry(entry)

        if self._dedup_keys is None:
            self._dedup_keys = self._load_dedup_keys()

        key = self._dedup_key(validated)
        if key in self._dedup_keys:
            return False

        line = json.dumps(validated, separators=(",", ":")) + "\n"
        encoded = line.encode("utf-8")

        # The lock is taken on a sidecar lock file (see memory/_filelock.py):
        # on Windows a byte-range lock on the data file itself is MANDATORY and
        # would block concurrent readers (e.g. the dashboard reading the audit
        # log). On POSIX this locks the data file, as upstream does.
        #
        # Rotation and append share ONE lock. On Windows `os.replace()` fails
        # with WinError 32 if another process has the live file open, so
        # rotating outside the append lock races with concurrent writers and
        # aborts the whole append.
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
                written = os.write(self._data_fd(), encoded)
                if written != len(encoded):
                    raise OSError(f"Partial write: {written}/{len(encoded)} bytes")
            finally:
                _HELD_LOCKS.discard(str(self.path))
                fcntl.flock(lock_fd, fcntl.LOCK_UN)
        finally:
            pass  # the lock fd is cached on the instance, not closed here

        self._dedup_keys.add(key)
        return True

    def read_all(self, *, validate: bool = True) -> list[dict]:
        """Read all pattern entries. Corrupted lines are skipped with a warning."""
        if not self.path.exists():
            return []

        entries = []
        with open(self.path, "r", encoding="utf-8") as f:
            for lineno, line in enumerate(f, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    entry = json.loads(line)
                except json.JSONDecodeError as e:
                    print(
                        f"WARNING: {self.path} line {lineno} is corrupted "
                        f"(skipping): {e}",
                        file=sys.stderr,
                    )
                    continue

                if validate:
                    try:
                        validate_pattern_entry(entry)
                    except SchemaError as e:
                        print(
                            f"WARNING: {self.path} line {lineno} failed "
                            f"validation (skipping): {e}",
                            file=sys.stderr,
                        )
                        continue

                entries.append(entry)

        return entries

    def match(self, *, vuln_class: str | None = None,
              tech_stack: list[str] | None = None) -> list[dict]:
        """Find patterns matching vuln class and/or overlapping tech stack.

        Args:
            vuln_class: Exact match on vuln_class field.
            tech_stack: Partial overlap match — returns patterns where ANY tech in
                        the query overlaps with the pattern's tech_stack.

        Returns:
            Matching patterns sorted by payout (highest first), then recency.
        """
        patterns = self.read_all()

        if vuln_class is not None:
            patterns = [p for p in patterns if p.get("vuln_class") == vuln_class]

        if tech_stack is not None:
            query_set = {t.lower() for t in tech_stack}
            patterns = [
                p for p in patterns
                if query_set & {t.lower() for t in p.get("tech_stack", [])}
            ]

        # Sort: highest payout first, then most recent
        patterns.sort(
            key=lambda p: (p.get("payout", 0), p.get("ts", "")),
            reverse=True,
        )

        return patterns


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
