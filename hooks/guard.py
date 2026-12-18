#!/usr/bin/env python3
"""guard.py — PreToolUse hook: stop the commands that destroy hunt state.

gstack measured this guard at 930/948 destructive commands caught with a 0.39%
false-positive rate. The same idea applies here, with different specifics: in a
bug-bounty repo the dangerous commands are not `git push --force` so much as the
ones that erase evidence you cannot reconstruct — findings, recon, scope history,
the lead board, session state.

Contract: Claude Code sends a JSON event on stdin with the tool name and input.
Exit 0 with no output = allow. To block, print JSON with permissionDecision
"deny" and a reason the model will see.

This is a *blocker*, not a warning, for the irreversible set. It is fail-open on
parse errors so a hook bug cannot wedge the session.
"""
from __future__ import annotations

import json
import os
import re
import sys

# Commands that can destroy hunt state irreversibly. (pattern, why)
BLOCK = [
    (r"\brm\s+(-[a-zA-Z]*[rR][a-zA-Z]*[fF]|-[a-zA-Z]*[fF][a-zA-Z]*[rR])\b.*(findings|recon|reports|memory|hunt-memory|scope)",
     "recursive delete inside findings/recon/reports/memory — evidence is unrecoverable"),
    (r"\bgit\s+clean\s+-[a-zA-Z]*[fFxd]",
     "git clean -fd destroys untracked findings and recon output"),
    (r"\bgit\s+reset\s+--hard",
     "git reset --hard discards uncommitted findings"),
    (r"\bgit\s+checkout\s+--\s+\.",
     "git checkout -- . discards uncommitted findings"),
    (r"\btruncate\s+.*(scope|findings|leads|memory)",
     "truncating scope/findings/leads destroys the record"),
    (r">\s*(?:\./)?(?:memory/leads/|findings/|recon/|scope\.(txt|json))",
     "redirecting output over scope/findings/recon overwrites evidence"),
    (r"\bfind\b.*-delete\b",
     "find -delete is an unbounded recursive delete"),
    (r"\bdrop\s+(table|database)\b|\bDELETE\s+FROM\b",
     "SQL DDL/DML against a live target — destructive and out of scope for testing"),
    (r"\b(?:curl|http|https?)\b.*(-X\s*(?:PUT|PATCH|DELETE)|--request\s+(?:PUT|PATCH|DELETE))",
     "state-changing HTTP method — must be deliberate; run it yourself or with --confirm-unsafe"),
]

# CSO sole-writer rule for findings/<id>/validation.json (bb-stack): the
# authoritative validation record is produced ONLY by deterministic tooling
# (validate_core) filed by the CSO. Direct writes — shell redirect/cp/tee or
# the Write/Edit tools — are denied. Workers write recon/<target>/bb-stack/
# outputs/<task>.json; they never mint statuses in findings/.
_VALIDATION_WRITE_RES = [
    (r">\s*[^\n|;&]*validation\.json\b", "redirect into validation.json bypasses validate_core"),
    (r"\btee\b[^|;&]*validation\.json\b", "tee into validation.json bypasses validate_core"),
    (r"\b(cp|mv|install)\b[^|;&]*\bvalidation\.json\s*(?:$|[|;&])", "copy/move into validation.json bypasses validate_core"),
    (r"\b(Set-Content|Out-File|Add-Content)\b[^|;&]*validation\.json\b", "PowerShell write into validation.json bypasses validate_core"),
]
# Hand-writes into findings/ (any file) are denied unless a known tool does it.
_FINDINGS_WRITE_RE = r"\b(cp|mv|tee|install|Set-Content|Out-File|Add-Content)\b[^|;&]*findings[/\\]"
_FINDINGS_TOOL_ALLOW = ("validate_core", "verifier.py", "poc_bundler",
                        "evidence_integrity", "lead_board.py")

# Softer signals: allow, but surface a note. Never blocks.
NOTE = [
    (r"\bgit\s+push\b.*(--force|-f)\b", "force push — confirm the branch"),
    (r"\bpip\s+install\b.*--break-system-packages", "system package mutation"),
    (r"\bnmap\b.*(-sS|-sU)\b", "privileged scan — ensure scope covers the hosts"),
    (r"\bsqlmap\b", "sqlmap — confirm it is the program's own test instance"),
]

FINDINGS_PATHS = ("findings", "recon", "reports", "memory", "hunt-memory")


def _invokes_allowlisted_tool(command: str) -> bool:
    """True only when the FIRST command segment actually invokes a known
    findings tool. A bare substring anywhere (comment, echo text, a later
    pipeline stage) must not waive the sole-writer checks — that was the
    substring bypass: `echo verifier.py > findings/F-1/validation.json`.
    Handles `python3|python|py|uv run <tool.py> ...` prefixes and leading
    VAR=value assignments."""
    first = re.split(r"[|;&\n]", command, maxsplit=1)[0].strip()
    tokens = [t.strip("\"'") for t in first.split()]
    while tokens and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", tokens[0]):
        tokens.pop(0)
    if not tokens:
        return False
    head = tokens[0].replace("\\", "/").rsplit("/", 1)[-1].lower()
    candidates = tokens[1:3] if head in ("python", "python3", "py", "uv") else tokens[:2]
    if head == "uv" :  # uv run [opts] <tool>
        candidates = [t for t in tokens[1:] if not t.startswith("-")][:2]
    return any(any(name in str(c).replace("\\", "/").lower()
                   for name in _FINDINGS_TOOL_ALLOW) for c in candidates)


def _decision(decision: str, reason: str) -> None:
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": decision,
            "permissionDecisionReason": reason,
        }
    }))


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return 0  # fail-open: a hook bug must not wedge the session

    tool = payload.get("tool_name") or payload.get("tool") or ""
    tool_input = payload.get("tool_input") or payload.get("input") or {}

    # Write/Edit tools: validation.json is tooling-produced only (see above).
    if tool in ("Write", "Edit"):
        fp = tool_input.get("file_path") or tool_input.get("path") or ""
        if re.search(r"findings[/\\][^/\\]*[/\\]validation\.json$", str(fp)):
            _decision("deny", "Blocked by guard: findings/<id>/validation.json is written "
                              "only by validate_core (filed by the CSO). Workers write "
                              "recon/<target>/bb-stack/outputs/<task>.json.")
            return 0
        return 0

    if tool not in ("Bash", "PowerShell", "shell_command"):
        return 0

    command = tool_input.get("command") or tool_input.get("CommandLine") or ""
    if not isinstance(command, str) or not command.strip():
        return 0

    for pattern, why in BLOCK:
        if re.search(pattern, command, re.I):
            _decision("deny", f"Blocked by guard: {why}. Re-run deliberately if this is intended.")
            return 0

    # CSO sole-writer: no hand-written validation.json via shell. Checks run
    # PER SEGMENT: a segment that invokes an allowlisted tool is waived only
    # for itself; every other segment (e.g. a `cp` chained after a legit
    # `verifier.py` call with `;`) is checked on its own.
    for segment in re.split(r"[|;&\n]", command):
        if not segment.strip() or _invokes_allowlisted_tool(segment):
            continue
        for pattern, why in _VALIDATION_WRITE_RES:
            if re.search(pattern, segment, re.I):
                _decision("deny", f"Blocked by guard: {why}. validation.json comes from "
                                  "validate_core (CSO-filed); workers write bb-stack/outputs/.")
                return 0
        if re.search(_FINDINGS_WRITE_RE, segment, re.I):
            _decision("deny", "Blocked by guard: hand-writing into findings/ — findings are "
                              "produced by verifier tooling (verifier.py/validate_core/"
                              "poc_bundler) and filed by the CSO; workers write "
                              "recon/<target>/bb-stack/outputs/<task>.json.")
            return 0

    for pattern, why in NOTE:
        if re.search(pattern, command, re.I):
            _decision("allow", f"guard note: {why}")
            return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
