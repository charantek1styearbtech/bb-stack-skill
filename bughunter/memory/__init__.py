"""
Hunt memory system — persistent journal, pattern database, and schema validation.

Runtime data stored at ~/.claude/projects/{project}/hunt-memory/
This package contains the code (read/write/validate), not the data.
"""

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
schemas = sibling('schemas')
validate_journal_entry = schemas.validate_journal_entry
validate_target_profile = schemas.validate_target_profile
validate_pattern_entry = schemas.validate_pattern_entry
validate_audit_entry = schemas.validate_audit_entry
make_research_event = schemas.make_research_event
validate_research_block = schemas.validate_research_block
pattern_db = sibling('pattern_db')
PatternDB = pattern_db.PatternDB
audit_log = sibling('audit_log')
AuditLog = audit_log.AuditLog
RateLimiter = audit_log.RateLimiter
CircuitBreaker = audit_log.CircuitBreaker
hunt_journal = sibling('hunt_journal')
HuntJournal = hunt_journal.HuntJournal
rotation = sibling('rotation')
DEFAULT_KEEP = rotation.DEFAULT_KEEP
DEFAULT_MAX_BYTES = rotation.DEFAULT_MAX_BYTES
list_backups = rotation.list_backups
purge_backups = rotation.purge_backups
rotate = rotation.rotate
rotate_if_needed = rotation.rotate_if_needed
total_bytes = rotation.total_bytes

__all__ = [
    "validate_journal_entry",
    "validate_target_profile",
    "validate_pattern_entry",
    "validate_audit_entry",
    "validate_research_block",
    "make_research_event",
    "PatternDB",
    "AuditLog",
    "HuntJournal",
    "RateLimiter",
    "CircuitBreaker",
    "DEFAULT_KEEP",
    "DEFAULT_MAX_BYTES",
    "list_backups",
    "purge_backups",
    "rotate",
    "rotate_if_needed",
    "total_bytes",
]
