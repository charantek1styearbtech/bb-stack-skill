# Proof contracts — what "proven" means per vulnerability class

Code: `bughunter/tools/proof_contracts.py` (`CONTRACTS`, `evaluate_contract`).
Enforced by: `validate_core.verify_finding_programmatic` Gate F (finding
dicts carry the class fields; unsatisfied ⇒ not `validated_finding`).
`verifier.py check` (bundle gate) evaluates the contract into its record
(`proof_contract` block) for the report gate but does not demote on it —
a bundle's evidence is its request/response pair, proven by marker
re-derivation; class fields don't exist there. A deterministic verifier
checks evidence requirements, reproducibility, and consistency — it cannot
declare arbitrary security impact proven by boolean. Impact fields below are
what the *evidence* must show; Blue/Auditor judge whether they truly
demonstrate impact, the CSO promotes.

## Contracts

| Class | Contract | Required evidence | Control | Impact must show | Fails when |
|---|---|---|---|---|---|
| IDOR/BOLA | `bola_v1` | object URL, second identity (`attacker_headers`/`identity_a`), `victim_marker` | A/B comparison: own object vs victim's | victim's data returned to attacker | fired with one identity; data is public-by-design |
| Auth bypass | `auth_bypass_v1` | URL, `success_marker` | marker reachable only in forbidden auth state | authorized-only content obtained | marker is public/login page |
| ATO | `ato_v1` | URL, `success_marker` | act as victim from clean session | victim action performed | cookie shown, never used; premised on stolen session |
| SSRF (also XXE/RCE/Log4Shell OOB) | `ssrf_v1` (+per-class) | URL, `oob_payloads`/`oob_interactions`/`internal_data` | internal reach beyond DNS | internal data or non-DNS interaction | DNS callback only |
| SQLi | `sqli_v1` | URL, `param` | `baseline_payload`/`error_signature`/`sleep_payload` differs benign | reproducible DB behavior | reflection without DB behavior |
| XSS | `xss_v1` | URL, `param(s)` | baseline payload does not execute | browser execution (`screenshot`/`executed_marker`) | reflected but escaped; self-XSS |
| Info disclosure | `info_disclosure_v1` | URL | — | `markers` matched on unauthorized content | public info / version banner |
| Open redirect | `redirect_v1` | URL, `param` | — | lands on `attacker_host` | relative redirect; chain unproven (validate_core chain table) |
| Business logic | `business_logic_v1` | URL, `expected[_behavior]`, `actual[_behavior]` | expected outcome stated first | `transaction_state`/`state_evidence` | outcome asserted, state not shown |
| CORS | `cors_v1` | URL, `acao` | `acac` true | credentialed PII exfiltration proven | reflection without credentials |
| CSRF | `csrf_v1` | URL, sensitive-action evidence | — | state actually changed | no proven state change |
| anything else | `generic_v1` | URL/endpoint | — | (oracle + gates decide) | no reproducible evidence |

## Verifier output shape

```json
{
  "lead_id": "L-102",
  "verdict": "PROVEN",
  "proof_contract": {
    "proof_contract": "bola_v1", "vuln_class": "idor",
    "checks": {"scope_valid": true, "control_test_present": true,
               "reproduction_passed": true, "evidence_complete": true,
               "impact_supported": true},
    "missing": [], "satisfied": true
  },
  "evidence_refs": ["bundle.json", "request.http", "response.http"]
}
```

`satisfied` = evidence complete + control present + impact supported.
`reproduction_passed` is injected by the caller from the oracle result;
`scope_valid` only when a scope decision backs the asset — the contract
never asserts either from thin air. Unsatisfied ⇒ not reportable, whatever
the marker did. Only the CSO promotes PROVEN + satisfied to approved.

## Evidence integrity

Seal a bundle, verify it before audit/verification:

```bash
python3 bughunter/tools/evidence_integrity.py build findings/<id>/poc_bundle
python3 bughunter/tools/evidence_integrity.py check findings/<id>/poc_bundle
```

Writes `evidence_manifest.json` (sha256 per file) in the bundle;
`verifier.py` re-checks when present and holds the finding on mismatch.
Integrity proves evidence wasn't edited after capture — it does not prove
the claim; that's the contract + gates above.
