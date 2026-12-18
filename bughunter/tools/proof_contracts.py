#!/usr/bin/env python3
"""Claim-specific proof contracts — what "proven" must mean per vuln class.

A generic boolean ("marker present") is not proof for every class: an IDOR
needs a cross-identity control, SSRF needs more than a DNS hit, XSS needs
execution evidence, business logic needs expected-vs-actual state. This
module formalizes, per canonical class, the required evidence fields, the
control condition, the reproduction requirement, the impact requirement, and
the known failure conditions — then evaluates a finding/evidence dict
against them deterministically.

This does NOT replace the live verifiers (`tools/verifiers/`) or the
validate_core gates (kill signals, chain-required, Q8). It sits on top:
the oracle must fire AND the class proof contract must be satisfied before
a finding may be promoted. Only the CSO promotes to a reportable finding;
consensus among agents is not proof.

Pure functions only — no network, no I/O. Import styles supported:
`tools.proof_contracts` (package) and `proof_contracts` (script dir on path).
"""
from __future__ import annotations

try:  # package import (bughunter on sys.path)
    from tools.verifiers import normalize_class
except Exception:  # script import (tools dir on sys.path)
    try:
        from verifiers import normalize_class  # type: ignore
    except Exception:  # standalone fallback: minimal alias map
        _FALLBACK = {"bola": "idor", "broken access control": "auth-bypass",
                     "authentication bypass": "auth-bypass",
                     "sql injection": "sqli", "info disclosure": "sensitive-file",
                     "information disclosure": "sensitive-file"}

        def normalize_class(name):  # type: ignore
            key = " ".join(str(name or "").strip().lower().replace("_", " ").split())
            return _FALLBACK.get(key, key.replace(" ", "-"))

# Each contract: required/control/impact are lists of any-of field groups.
# A group is satisfied when ANY field in it is present and non-empty in the
# evidence dict. Field names are the ones the deterministic verifiers in
# tools/verifiers/ actually consume, so a contract-satisfied finding is one
# a verifier could have run on.
CONTRACTS: dict[str, dict] = {
    "idor": {
        "name": "bola_v1",
        "required": [["victim_object_url", "url", "endpoint"],
                     ["attacker_headers", "identity_a"],
                     ["victim_marker"]],
        "control": [["attacker_headers", "identity_a"], ["victim_marker"]],
        "reproduction": "A reads own object (control) and B's object returns B's data, fresh session",
        "impact": [["victim_marker"]],
        "failure_conditions": ["single identity only", "data returned is public-by-design",
                               "no control comparison"],
    },
    "auth-bypass": {
        "name": "auth_bypass_v1",
        "required": [["url", "endpoint"], ["success_marker"]],
        "control": [["success_marker"]],
        "reproduction": "protected resource reachable in the forbidden authentication state; marker is authorized-only content",
        "impact": [["success_marker"]],
        "failure_conditions": ["marker reachable by design unauthenticated",
                               "redirect/login page treated as success"],
    },
    "ato": {
        "name": "ato_v1",
        "required": [["url", "endpoint"], ["success_marker"]],
        "control": [["success_marker"]],
        "reproduction": "captured/recovered session acts as the victim from a clean session",
        "impact": [["victim_action_evidence", "acted_as_victim", "success_marker"]],
        "failure_conditions": ["valid cookie shown but never used as victim",
                               "premised on an already-stolen session"],
    },
    "ssrf": {
        "name": "ssrf_v1",
        "required": [["url", "endpoint"],
                     ["oob_payloads", "oob_interactions", "callback_evidence", "internal_data"]],
        "control": [["internal_data", "oob_interactions"]],
        "reproduction": "server-side fetch crosses a boundary; internal content or non-DNS interaction observed",
        "impact": [["internal_data", "oob_interactions"]],
        "failure_conditions": ["DNS callback only", "callback with no internal reach"],
    },
    "sqli": {
        "name": "sqli_v1",
        "required": [["url", "endpoint"], ["param", "params"]],
        "control": [["error_signature", "sleep_payload", "baseline_payload", "boolean_pair"]],
        "reproduction": "reproducible database behavior (error/timing/boolean) differing from benign baseline",
        "impact": [["error_signature", "sleep_payload", "boolean_pair"]],
        "failure_conditions": ["reflection/error page without DB behavior", "no benign baseline"],
    },
    "xss": {
        "name": "xss_v1",
        "required": [["url", "endpoint"], ["params", "param"]],
        "control": [["baseline_payload", "benign_value"]],
        "reproduction": "payload executes in a browser-controlled context",
        "impact": [["screenshot", "executed_marker", "browser_execution"]],
        "failure_conditions": ["payload reflected but escaped/no execution context",
                               "self-XSS only"],
    },
    "sensitive-file": {
        "name": "info_disclosure_v1",
        "required": [["url", "endpoint"]],
        "control": [],
        "reproduction": "unauthorized exposure reproduced without collecting unrelated sensitive data",
        "impact": [["markers", "marker_matched", "sensitive_content_evidence"]],
        "failure_conditions": ["exposed content is public-by-design",
                               "version banner only"],
    },
    "open-redirect": {
        "name": "redirect_v1",
        "required": [["url", "endpoint"], ["param"]],
        "control": [],
        "reproduction": "victim browser lands on attacker-controlled host",
        "impact": [["attacker_host", "payload"]],
        "failure_conditions": ["relative redirect only", "chain required but unproven"],
    },
    "business-logic": {
        "name": "business_logic_v1",
        "required": [["url", "endpoint"],
                     ["expected_behavior", "expected"],
                     ["actual_behavior", "actual"]],
        "control": [["expected_behavior", "expected"]],
        "reproduction": "expected vs actual workflow outcome with transaction/state evidence",
        "impact": [["transaction_state", "state_evidence"]],
        "failure_conditions": ["state asserted without transaction evidence"],
    },
    "cors": {
        "name": "cors_v1",
        "required": [["url", "endpoint"], ["acao"]],
        "control": [["acac"]],
        "reproduction": "credentialed cross-origin read succeeds in a browser",
        "impact": [["acac"], ["pii_exfiltrated"]],
        "failure_conditions": ["reflection without ACAC", "no credentialed exfiltration"],
    },
    "csrf": {
        "name": "csrf_v1",
        "required": [["url", "endpoint"],
                     ["sensitive_action_evidence", "state_change_evidence"]],
        "control": [],
        "reproduction": "cross-site request performs the sensitive action in victim session",
        "impact": [["sensitive_action_evidence", "state_change_evidence"]],
        "failure_conditions": ["no state change proven", "GET that changes nothing"],
    },
}

# Classes whose verifier is the OOB oracle share the ssrf contract shape.
for _oob in ("xxe", "rce", "log4shell"):
    CONTRACTS[_oob] = dict(CONTRACTS["ssrf"], name=f"{_oob}_v1")

GENERIC_CONTRACT = {
    "name": "generic_v1",
    "required": [["url", "endpoint"]],
    "control": [],
    "reproduction": "re-derive the finding from scratch; marker present in original and fresh response",
    "impact": [],
    "failure_conditions": ["no reproducible evidence"],
}


# Classes with contracts but no registered live verifier: normalize_class
# (keyed on tools/verifiers REGISTRY) returns "" for these, so map them here.
_EXTRA_ALIASES = {
    "business logic": "business-logic",
    "businesslogic": "business-logic",
    "ato": "ato",
    "account takeover": "ato",
    "cors": "cors",
    "csrf": "csrf",
}


def _canon(vuln_class: str) -> str:
    key = " ".join(str(vuln_class or "").strip().lower()
                   .replace("_", " ").replace("-", " ").split())
    if key in _EXTRA_ALIASES:
        return _EXTRA_ALIASES[key]
    return normalize_class(vuln_class or "")


def contract_for(vuln_class: str) -> dict:
    """Return the proof contract for a class (generic_v1 if none specific)."""
    return CONTRACTS.get(_canon(vuln_class), GENERIC_CONTRACT)


def _present(evidence: dict, field: str) -> bool:
    v = evidence.get(field)
    return v is not None and v != "" and v != [] and v is not False


def _groups_ok(evidence: dict, groups: list) -> tuple[bool, list[str]]:
    missing = []
    for group in groups or []:
        if not any(_present(evidence, f) for f in group):
            missing.append("|".join(group))
    return (not missing), missing


def evaluate_contract(vuln_class: str, evidence: dict) -> dict:
    """Evaluate an evidence/finding dict against the class proof contract.

    Returns {"proof_contract", "vuln_class", "checks", "missing", "satisfied"}.
    `satisfied` requires complete evidence + control + impact fields.
    `reproduction_passed`/`scope_valid` are caller-asserted when known
    (validate_core injects reproduction from the oracle result; verifier.py
    from its verdict) — they are reported in checks but the caller's own
    gates remain authoritative for them.
    """
    contract = contract_for(vuln_class)
    canon = _canon(vuln_class)
    ev_ok, ev_missing = _groups_ok(evidence, contract["required"])
    ctl_ok, ctl_missing = _groups_ok(evidence, contract["control"])
    imp_ok, imp_missing = _groups_ok(evidence, contract["impact"])
    repro = evidence.get("reproduction_passed")
    if not isinstance(repro, bool):
        repro = bool(evidence.get("reproduce") or evidence.get("reproduction"))
    scope = evidence.get("scope_valid")
    if not isinstance(scope, bool):
        scope = None
    missing = []
    for m in ev_missing + ctl_missing + imp_missing:
        if m not in missing:
            missing.append(m)
    return {
        "proof_contract": contract["name"],
        "vuln_class": canon or str(vuln_class or ""),
        "checks": {
            "scope_valid": scope,
            "control_test_present": ctl_ok,
            "reproduction_passed": repro,
            "evidence_complete": ev_ok,
            "impact_supported": imp_ok,
        },
        "missing": missing,
        "satisfied": bool(ev_ok and ctl_ok and imp_ok),
        "reproduction_requirement": contract["reproduction"],
        "failure_conditions": contract["failure_conditions"],
    }
