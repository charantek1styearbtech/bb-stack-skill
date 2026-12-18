"""guard.py — CSO sole-writer rule for findings/<id>/validation.json.

The bb-stack adjudication rule ("only the CSO approves final finding
status") is enforced mechanically: direct writes to validation.json via
shell redirect/cp/tee or the Write/Edit tools are denied; the file is
produced only by validate_core tooling. Workers write outputs/<task>.json.
"""

import json
import subprocess
import sys
from pathlib import Path

GUARD = Path(__file__).resolve().parents[1] / "hooks" / "guard.py"


def _run(payload: dict) -> str:
    proc = subprocess.run(
        [sys.executable, str(GUARD)], input=json.dumps(payload),
        capture_output=True, text=True, timeout=30,
    )
    assert proc.returncode == 0, proc.stderr
    return proc.stdout


def _bash(cmd: str) -> str:
    return _run({"tool_name": "Bash", "tool_input": {"command": cmd}})


def _denied(out: str) -> bool:
    return '"permissionDecision": "deny"' in out or '"permissionDecision":"deny"' in out


def test_shell_redirect_into_validation_json_denied():
    out = _bash("echo '{\"verdict\":\"claim\"}' > findings/F-1/validation.json")
    assert _denied(out)


def test_cp_into_validation_json_denied():
    out = _bash("cp evil.json findings/F-1/validation.json")
    assert _denied(out)


def test_substring_bypass_redirect_denied():
    # roast finding: merely mentioning an allowlisted tool name in the same
    # command must not waive the sole-writer check
    out = _bash("echo verifier.py > findings/F-1/validation.json")
    assert _denied(out)


def test_substring_bypass_cp_denied():
    out = _bash("cp evil.json findings/F-1/validation.json # validate_core")
    assert _denied(out)


def test_later_pipeline_tool_does_not_waive():
    out = _bash("echo x > findings/F-1/validation.json; python3 bughunter/tools/verifier.py check findings/F-1")
    assert _denied(out)


def test_second_segment_cp_after_tool_denied():
    # roast finding: allowlist waives only its own segment, not later ones
    out = _bash("python3 bughunter/tools/verifier.py check findings/F-1; cp evil.json findings/F-1/validation.json")
    assert _denied(out)


def test_second_segment_tee_after_tool_denied():
    out = _bash("python3 bughunter/tools/verifier.py check findings/F-1; tee findings/F-1/validation.json < evil")
    assert _denied(out)


def test_second_segment_setcontent_after_tool_denied():
    out = _bash("python3 bughunter/tools/verifier.py check findings/F-1; Set-Content findings/F-1/validation.json evil")
    assert _denied(out)


def test_validate_core_tool_write_allowed():
    out = _bash("python3 bughunter/tools/validate_core.py --write-dir findings/F-1")
    assert not _denied(out)


def test_hand_write_into_findings_denied():
    out = _bash("cp notes.md findings/F-1/report.md")
    assert _denied(out)


def test_write_tool_validation_json_denied():
    out = _run({"tool_name": "Write", "tool_input": {
        "file_path": "findings/F-1/validation.json",
        "content": '{"status": "validated_finding"}'}})
    assert _denied(out)


def test_worker_output_write_allowed():
    out = _run({"tool_name": "Write", "tool_input": {
        "file_path": "recon/t.example/bb-stack/outputs/T-0001.json",
        "content": '{"verdict": "claim"}'}})
    assert not _denied(out)


def test_report_write_tool_allowed():
    # the writer's report.md is a legitimate Write-tool target
    out = _run({"tool_name": "Write", "tool_input": {
        "file_path": "findings/F-1/report.md", "content": "# report"}})
    assert not _denied(out)
