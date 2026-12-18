"""Proof contracts, evidence integrity, scope decisions, lead state machine.

These pin the bb-stack trust layer:
- proof_contracts.py — per-class evidence/control/impact requirements.
- evidence_integrity.py — sha256 bundle manifests (tamper = mismatch).
- scope_checker.scope_decision — immutable per-asset authorization records.
- lead_board state machine — legal transitions enforced, terminal states
  never reopen, review history + terminal_reason recorded.
"""

import pytest

import evidence_integrity as ei
import lead_board as lb
import proof_contracts as pc
import scope_checker as sc


# --------------------------------------------------------------------------
# proof contracts
# --------------------------------------------------------------------------

def test_bola_contract_satisfied_with_control_and_marker():
    ev = evaluate = pc.evaluate_contract("idor", {
        "url": "https://t.example/api/v2/invoices/2",
        "attacker_headers": {"Authorization": "Bearer A"},
        "victim_marker": "B-CONFIDENTIAL",
        "reproduction_passed": True,
    })
    assert ev["proof_contract"] == "bola_v1"
    assert ev["satisfied"] is True
    assert ev["checks"]["control_test_present"] is True
    assert ev["checks"]["impact_supported"] is True


def test_bola_alias_and_missing_marker_fails():
    ev = pc.evaluate_contract("BOLA", {
        "url": "https://t.example/api/v2/invoices/2",
        "attacker_headers": {"Authorization": "Bearer A"},
    })
    assert ev["proof_contract"] == "bola_v1"
    assert ev["satisfied"] is False
    assert any("victim_marker" in m for m in ev["missing"])


def test_ssrf_dns_only_does_not_satisfy_impact():
    ev = pc.evaluate_contract("ssrf", {
        "url": "https://t.example/fetch",
        "oob_payloads": ["http://cb.example/x"],
    })
    assert ev["checks"]["impact_supported"] is False
    assert ev["satisfied"] is False


def test_xss_requires_execution_evidence():
    base = {"url": "https://t.example/s", "param": "q", "baseline_payload": "hello"}
    assert pc.evaluate_contract("xss", base)["satisfied"] is False
    with_shot = dict(base, screenshot="shot.png")
    assert pc.evaluate_contract("xss", with_shot)["checks"]["impact_supported"] is True


def test_business_logic_contract():
    ok = pc.evaluate_contract("business logic", {
        "url": "https://t.example/checkout",
        "expected_behavior": "total = 100",
        "actual_behavior": "total = 0",
        "transaction_state": {"order_total": 0},
    })
    assert ok["proof_contract"] == "business_logic_v1"
    assert ok["satisfied"] is True
    bare = pc.evaluate_contract("business-logic", {
        "url": "https://t.example/checkout",
        "expected_behavior": "100", "actual_behavior": "0"})
    assert bare["satisfied"] is False


def test_unknown_class_gets_generic_contract():
    ev = pc.evaluate_contract("some-novel-class", {"url": "https://t.example/x"})
    assert ev["proof_contract"] == "generic_v1"
    assert ev["satisfied"] is True
    assert pc.evaluate_contract("some-novel-class", {})["satisfied"] is False


# --------------------------------------------------------------------------
# evidence integrity
# --------------------------------------------------------------------------

def test_manifest_roundtrip_and_tamper_detection(tmp_path):
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "bundle.json").write_text('{"schema": "poc-bundle/1"}')
    (bundle / "request.http").write_text("GET / HTTP/1.1\r\nHost: t.example\r\n")
    (bundle / "response.http").write_text("HTTP/1.1 200 OK\r\n\r\nsecret")

    manifest = ei.write_manifest(str(bundle))
    assert set(manifest["files"]) == {"bundle.json", "request.http", "response.http"}
    assert ei.check_bundle(str(bundle))["ok"] is True

    (bundle / "response.http").write_text("HTTP/1.1 200 OK\r\n\r\nEDITED")
    result = ei.check_bundle(str(bundle))
    assert result["ok"] is False
    assert result["mismatched"] == ["response.http"]


def test_integrity_missing_file_and_absent_manifest(tmp_path):
    assert ei.check_bundle(str(tmp_path))["available"] is False
    bundle = tmp_path / "b"
    bundle.mkdir()
    (bundle / "bundle.json").write_text("{}")
    ei.write_manifest(str(bundle))
    (bundle / "bundle.json").unlink()
    result = ei.check_bundle(str(bundle))
    assert result["ok"] is False
    assert result["missing"] == ["bundle.json"]


# --------------------------------------------------------------------------
# scope decisions
# --------------------------------------------------------------------------

def test_scope_decision_record_shape():
    checker = sc.ScopeChecker(["*.example.com"])
    rec = sc.scope_decision(checker, "api.example.com", snapshot_id="scope-v1")
    assert rec["decision"] == "IN_SCOPE"
    assert rec["matched_rule"] == "*.example.com"
    assert rec["authorization_source"] == "scope_checker"
    assert rec["scope_snapshot"] == "scope-v1"
    assert rec["checked_at"]


def test_scope_decision_out_of_scope_recorded_not_authorized():
    checker = sc.ScopeChecker(["*.example.com"])
    rec = sc.scope_decision(checker, "third-party.other.com", snapshot_id="scope-v1")
    assert rec["decision"] == "OUT_OF_SCOPE"
    assert rec["matched_rule"] is None


# --------------------------------------------------------------------------
# lead state machine
# --------------------------------------------------------------------------

@pytest.fixture
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(lb, "LEADS_DIR", str(tmp_path / "leads"))
    return tmp_path


def _only_lead(target="t.example"):
    leads = lb.load_ledger(target)
    assert len(leads) == 1
    return leads[0]


def test_legal_transition_table():
    assert lb.legal_transition("new", "triaged")
    assert lb.legal_transition("investigating", "candidate")
    assert lb.legal_transition("verification", "proven")
    assert not lb.legal_transition("investigating", "proven")  # no skipping gates
    assert not lb.legal_transition("killed", "investigating")  # terminal stays terminal
    assert lb.legal_transition("candidate", "killed")          # kill always allowed


def test_touch_enforces_machine_records_history_and_terminal_reason(isolated):
    lb.add("t.example", "hunt-idor", "https://t.example/api/inv/2", "manual", "high",
           hypothesis="A reads B invoice", owner="bb-scout")
    lead = _only_lead()
    assert lead["hypothesis"] == "A reads B invoice"
    assert lead["owner"] == "bb-scout"

    lb.touch("t.example", lead["id"], "assigned", "to specialist", actor="bb-cso")
    lb.touch("t.example", lead["id"], "investigating", "started", actor="bb-specialist")
    lead = _only_lead()
    assert lead["attempt_count"] == 1
    assert lead["owner"] == "bb-specialist"
    assert [h["to"] for h in lead["review_history"]] == ["assigned", "investigating"]

    # illegal jump refused, state unchanged
    lb.touch("t.example", lead["id"], "proven", "trust me")
    assert _only_lead()["status"] == "investigating"

    lb.touch("t.example", lead["id"], "killed", "server enforces membership",
             actor="bb-adversary")
    lead = _only_lead()
    assert lead["status"] == "killed"
    assert lead["terminal_reason"] == "server enforces membership"

    # terminal never reopens
    lb.touch("t.example", lead["id"], "investigating", "retry")
    assert _only_lead()["status"] == "killed"


def test_canonical_review_path(isolated):
    lb.add("t.example", "hunt-idor", "https://t.example/api/inv/2", "manual", "high")
    lid = _only_lead()["id"]
    for status in ("triaged", "assigned", "investigating", "candidate",
                   "adversary_review", "blue_review", "qa_review",
                   "evidence_audit", "verification", "proven",
                   "cso_approved", "report_ready", "reported", "closed"):
        lb.touch("t.example", lid, status, f"-> {status}")
        assert _only_lead()["status"] == status, status
