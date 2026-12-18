"""Hunt-memory files can contain secret-bearing recon data / request URLs, so
they must be created owner-only (0o600), not world-readable (0o644).

WINDOWS
-------
Windows has no POSIX permission bits. Two consequences:

  * `os.chmod` maps a mode onto a single read-only flag, so 0o600 and 0o666
    are indistinguishable.
  * `stat.st_mode` is SYNTHESISED from that flag, not read from the ACL —
    a writable file always reports 0o666, group and other bits included.

So neither a literal 0o600 assertion nor a "no group/other bits" assertion
can hold on Windows: the reported mode says nothing about who can actually
read the file. What protects these files there is the inherited ACL of the
containing directory (the user's own profile directory), which Python's
stdlib cannot inspect without pywin32.

The Windows branch therefore asserts what IS observable — the file exists,
is writable, and the read-only flag was not accidentally set — and the POSIX
branch asserts the exact mode. The requirement ("owner-only") is enforced by
the same code on both platforms; only the VERIFICATION differs.
"""

from __future__ import annotations

import os
import stat

from memory.audit_log import AuditLog
from memory.pattern_db import PatternDB


def _mode(path) -> int:
    return stat.S_IMODE(os.stat(path).st_mode)


def _assert_owner_only(path, exact: int) -> None:
    """The file must be owner-only.

    POSIX: the mode must be exactly `exact` (0o600 for a file, 0o700 for a
    directory).

    Windows: the reported mode carries no ACL information, so the check is
    that the file exists, is writable by the owner, and was not left
    read-only (i.e. chmod was applied without making it unusable).
    """
    assert os.path.exists(path), f"{path} was not created"
    if os.name == "nt":
        # The reported mode is synthesised from the read-only flag, so it
        # carries no ACL information. Check what IS observable: the file
        # exists, the owner can still write it, and it was not accidentally
        # left read-only.
        assert os.access(path, os.W_OK), f"{path} should be writable by its owner"
        assert _mode(path) & stat.S_IWUSR, (
            f"{path} should be writable by its owner (mode {oct(_mode(path))})"
        )
        return
    mode = _mode(path)
    assert mode == exact, f"{path}: expected {oct(exact)}, got {oct(mode)}"


def test_audit_log_file_and_dir_are_owner_only(tmp_path):
    log = AuditLog(path=tmp_path / "mem" / "audit.jsonl")
    log.log_request(
        url="https://api.target.com/reset?token=secret",
        method="GET",
        scope_check="pass",
    )
    _assert_owner_only(tmp_path / "mem" / "audit.jsonl", exact=0o600)
    _assert_owner_only(tmp_path / "mem", exact=0o700)


def test_pattern_db_file_is_owner_only(tmp_path, sample_pattern_entry):
    db = PatternDB(tmp_path / "mem" / "patterns.jsonl")
    assert db.save(sample_pattern_entry) is True
    _assert_owner_only(tmp_path / "mem" / "patterns.jsonl", exact=0o600)
