# Shared research state — layout and schemas

No new workspace tree. `bb-stack` maps onto this repo's existing roots:

```
recon/<target>/                        # recon output (unchanged tools)
├── architecture.md                    # bb-appintel output
├── flows/ …                           # captured traffic (evidence refs)
└── bb-stack.json                      # CSO-owned project state (this file)
└── bb-stack/
    └── outputs/<task-id>.md|json      # Prompt Engineer prompts + agent outputs

memory/leads/<target>.jsonl            # lead board — the task/lead ledger
                                       # (lead_board.py ingest|show|next|touch|add)
findings/<id>/                         # poc_bundle/, validation.json, report.md
hunt-memory/journal.jsonl              # long-term operator journal (unchanged)
```

Rules: agents write their own task outputs; **only the CSO (`bb-cso`) changes
final finding status** in `bb-stack.json`. Every record carries ids,
timestamps, and evidence refs so a fresh session resumes without re-asking.

## `recon/<target>/bb-stack.json` (CSO-owned)

```json
{
  "target": "example.com",
  "scope_domains": ["*.example.com"],
  "scope_mode": "denylist",
  "scope_checked_at": "2026-12-15T10:00:00Z",
  "scope_checker": "scope_checker.py --domain *.example.com --explain",
  "scope_snapshot": "scope-v1",
  "scope_decisions": [
    {"asset": "api.example.com", "decision": "IN_SCOPE",
     "matched_rule": "*.example.com", "authorization_source": "scope_checker",
     "checked_at": "…", "scope_snapshot": "scope-v1"}
  ],
  "program_policy_ref": "recon/example.com/policy.md",
  "program_policy_sha256": "<sha256 of stored full policy text, or null if policy_unknown>",
  "stage": "initializing|recon|account_provisioning|planning|executing|validating|policy_check|iterating|reporting|done|blocked",
  "rag": {"present": true, "mode": "injected-with-request"},
  "accounts": [
    {"alias": "researcher+a@own.domain", "role": "attacker-A",
     "profile": "bb-example-A", "status": "ready|handoff:captcha|handoff:mfa|blocked_needs_alias",
     "vault_ref": "recon/example.com/sessions/attacker-A.env",
     "alias_ref": "hunt-memory/operator_aliases.json#hackerone/attacker-A",
     "token_meta": {"keys": ["ATTACKER_A_ACCESS_TOKEN", "ATTACKER_A_COOKIE_HEADER"],
                    "access_exp": "2026-12-16T13:00:00Z", "fp_sha256_8": "a1b2c3d4"},
     "owns": ["org-A", "invoice-A1"]}
  ],
  "mcp_registry": [
    {"server": "bughunter", "tool": "<as installed>", "purpose": "…",
     "state_changing": false, "department": "recon",
     "restrictions": "scope-checked hosts only"}
  ],
  "hypotheses": [
    {"id": "H-014", "statement": "…", "source": "bb-appintel observed | injected RAG | lead L-0103",
     "status": "open|testing|confirmed|refuted|parked",
     "discovered_from": "L-0103", "related_to": ["H-009"],
     "depends_on": [], "supports": [], "contradicts": [],
     "confidence_factors": {"reproducible": false, "independently_confirmed": false,
       "evidence_complete": false, "impact_demonstrated": false,
       "contradictory_evidence": false, "scope_certain": true}}
  ],
  "negative_knowledge": [
    {"hypothesis": "Invoice endpoint exposes cross-tenant data",
     "result": "DISPROVEN", "reason": "Server enforces organization membership",
     "evidence": ["control-test-01.json"],
     "retest_condition": "New endpoint or changed authorization behavior"}
  ],
  "tasks": [
    {"id": "T-0012", "agent": "bb-spec-idor", "objective": "…",
     "depends_on": ["T-0003"], "lane": "agent|swarm",
     "idempotency_key": "T-0012",
     "status": "queued|running|done|killed|blocked|superseded_by:T-0020",
     "model_tier": "haiku|opus",
     "attempt_count": 0, "started_at": "…", "heartbeat_at": "…",
     "prompt_ref": "recon/example.com/bb-stack/outputs/T-0012.md",
     "output_ref": "recon/example.com/bb-stack/outputs/T-0012.json",
     "evidence_refs": ["…"], "updated_at": "…"}
  ],
  "pending_questions": [
    {"q_id": "Q-7f3a", "task_id": "T-0012", "lead_id": "L-0103",
     "subject": "bb-stack question [Q-7f3a] example.com — T-0012",
     "question": "…", "options": ["…"],
     "sent_at": "…", "expires_at": "…",
     "status": "awaiting_reply|answered|superseded",
     "answer": "…", "answered_at": "…", "answer_sha256": "…"}
  ],
  "stale_events": [
    {"task_id": "T-0007", "action": "retire_and_requeue", "minutes_silent": 47,
     "at": "…", "by": "bb-stale-manager"}
  ],
  "findings_registry": [
    {"id": "F-001", "lead_id": "L-0107", "status": "candidate|challenged|proven|reported",
     "dir": "findings/F-001/"}
  ],
  "coverage": {"invoked": ["hunt-idor"], "never_invoked": ["hunt-sqli"]},
  "budget": {"workers": 2, "specialist_cap": 2, "max_leads": 20,
             "per_host_request_budget": {"api.example.com": 500},
             "per_lead_research_budget": {"max_minutes": 30, "max_requests": 200},
             "spent_by_host": {"api.example.com": 0}, "spent_note": "…"},
  "loop": {"iteration": 0, "new_leads_history": [12, 3],
           "stop_reason": null},
  "models": {"specialist": "inherited-session (unpinned)", "adversary": "inherited-session (unpinned)",
             "blue": "inherited-session (unpinned)", "qa": "inherited-session (unpinned)",
             "evidence_auditor": "inherited-session (unpinned)", "cso": "inherited-session (unpinned)"},
  "single_model_run": true
}
```

## Operator questions — `pending_questions[]` (Ground Rule 10)

The Manager is the sole sender (CSO approves scope/unsafe-action wording).
Email subject: `bb-stack question [<q_id>] <target> — <task-id>`; the
operator replies by email keeping the subject, answer on the first line.
Each iteration polls the mailbox via the email MCP: accept only replies
from the operator's configured address matching an open Q-ID (`Re:` +
Q-ID), newest first, consume once (`answered` + `answer_sha256`), resume
the task. Secret-looking answers are never stored here (vault/handback).
At `expires_at` the question stays pending in the receipt; re-asking
mints a new Q-ID and supersedes the old (late replies ignored).

## Operator alias registry — `hunt-memory/operator_aliases.json` (Rule 11)

Persistent across targets/programs, gitignored with `hunt-memory/`.
Identity checks it **before every signup** and reuses matching
program+role aliases (e.g. the HackerOne account) across hunts; updates
`last_used_at`/`status` on use and registers new accounts on success:

```json
{"aliases": [
  {"program": "hackerone", "platform": "hackerone.com",
   "username": "operator_alias_h1", "email_alias": "researcher+h1@own.domain",
   "role": "attacker-A", "portal_url": "https://hackerone.com/users/sign_up",
   "target": "example.com", "vault_ref": "recon/example.com/sessions/attacker-A.env",
   "created_at": "…", "last_used_at": "…",
   "status": "ready|needs_reauth|handoff:captcha"}
]}
```

**Never stored here:** passwords, OTPs, cookies, JWTs, 2FA seeds — a
`vault_ref` pointer only. Reuse means logging in *as* that alias (the
password comes from the operator / tunnel entry, never from this file);
a missing role gets provisioned, then registered.

## MCP capability registry

Discovered at runtime from installed servers — never assumed. Plugin ships
`hackerone` and `bughunter` (`.claude-plugin/plugin.json`); browser-utility /
Playwright / email servers only if the operator installed them (an email MCP,
when present, serves Identity signup OTPs — scoped, read-once). Record what exists;
pick Browser MCP for navigation/registration inspection, Playwright MCP for
repeatable flows — one path per job. Missing tooling degrades the lane
(`blocked_tool`), it never get invented.

## RAG state

RAG is already implemented upstream and injected with the original request.
`bb-stack` stores only `rag.present` (was a context block injected?) — never
the corpus, never query results, never a retrieval interface. Slices live
inside individual task prompts (`task-prompt-template.md` §6), tagged
`UNVALIDATED`, source labels verbatim.

## Forbidden in ANY state file, prompt, output, or log

passwords · session cookies · OTPs · API tokens/secrets · captured victim
credentials. Sole reading exception: an email OTP for the operator's own alias,
read transiently from a configured email MCP during signup and used
immediately — reading is allowed, persisting never is. **Sole vault exception:**
extracted session material (cookies/JWTs) may persist ONLY in
`recon/<target>/sessions/<role>.env` (gitignored, restrictive permissions,
loaded via `credential_store.py`); state holds `vault_ref` + redacted
`token_meta` only, and values must never appear in prompts/outputs/logs.
Accounts are alias + role + browser-profile name + owned-object
map only. Sessions persist inside the browser profile / auth helper, nowhere
else. This includes `bb-stack.json`, task prompts, lead notes, and reports
(mask other users' data in reports: enough to prove impact, no more).

## Session vault (auth testing)

```
recon/<target>/sessions/<role>.env   # gitignored (recon/ ignored); 0600 best-effort
ATTACKER_A_COOKIE_HEADER=...  ATTACKER_A_ACCESS_TOKEN=...  ATTACKER_A_REFRESH_TOKEN=...  ATTACKER_A_ID_TOKEN=...
```

Written only by `bb-identity` after successful signup/login (browser/
Playwright extraction, email-MCP OTP read-once; CAPTCHA/MFA → operator
handoff via Manager, unauth work continues). Passwords are never vaulted.
Specialists consume env-var NAMES from their task prompt §7 and expand
locally (curl/Burp/Playwright per task grant); Burp gets the short-lived
access token only. Refresh rotation is Identity/Manager-owned; expiry →
`blocked:session_expired`. PoC bundles redact vault values to
`‹redacted:$VAR›` placeholders resolved at rerun time — evidence never
carries live tokens.

## Scope decisions (immutable snapshot, per-asset authorization)

`scope_snapshot` is fixed at initialization (e.g. `scope-v1`) and the domain
list behind it never widens mid-run. Every newly discovered asset — new API
hostname, third-party integration, redirect or CNAME target — gets its own
append-only record in `scope_decisions[]`, produced only by the deterministic
checker (never by an agent):

```bash
python3 bughunter/tools/scope_checker.py api.example.com --domain '*.example.com' --explain --json --snapshot-id scope-v1 --scope-mode denylist
# → {"scope_decision": {"asset": "api.example.com", "decision": "IN_SCOPE",
#     "matched_rule": "*.example.com", "authorization_source": "scope_checker",
#     "checked_at": "…", "scope_snapshot": "scope-v1"}, …}
```

Out-of-scope decisions are recorded and the asset is never investigated.
Redirects/CNAME relationships do not authorize anything by themselves.

**Precedence (operator standing instruction — denylist mode):** an asset
on the out-of-scope (exclusion) list is out of scope — explicit exclusion
always wins, even if it also matches an in-scope pattern. An asset absent
from the out-of-scope list is in scope, whether or not it appears in the
in-scope list. Malformed/unparseable assets stay out in both modes.
`scope_checker.py` implements this via `--scope-mode denylist`
(`explain()` → IN when unmatched-and-not-excluded); bb-stack invocations
must pass the mode recorded in `scope_mode` so code and policy agree.

## Proof contracts & evidence integrity

Per-class proof requirements live in code, not prose: `tools/proof_contracts.py`
(table: `references/proof-contracts.md`). `validate_core` (Gate F) and
`verifier.py` both evaluate them; unsatisfied = not reportable, even if an
oracle fired. Evidence files can be hash-sealed per bundle:

```bash
python3 bughunter/tools/evidence_integrity.py build findings/<id>/poc_bundle
python3 bughunter/tools/evidence_integrity.py check findings/<id>/poc_bundle   # exit 1 unless ok
```

`verifier.py` verifies the sidecar when present and holds the finding on
mismatch; it also records the bundle's proof-contract evaluation (enforcement
of contract satisfaction lives in `validate_core` Gate F on the findings
path). Only the CSO promotes PROVEN + contract-satisfied to approved.

## Lead state machine

`lead_board.py` enforces legal transitions (`TRANSITIONS` in the tool;
`touch` refuses illegal ones, terminal states never reopen):

```
new → triaged → assigned → investigating → candidate → adversary_review
  → blue_review → qa_review → evidence_audit → verification → proven
  → cso_approved → report_ready → reported → closed
held / chainer step aside and re-enter; parked resumes into the flow.
killed | rejected | closed are terminal → new evidence = NEW linked lead
  (add --discovered-from <id>), never a reopen/repeat.
```

Every lead carries: `owner`, `created_by`, `hypothesis`, `attempt_count`
(incremented on assignment/investigation), `supporting_evidence`,
`contradicting_evidence`, `review_history[]` (from/to/note/actor/at, appended
by `touch --actor`), `terminal_reason` (from the killing note), and graph
fields `discovered_from` / `related_to`. Legacy statuses
(`investigating|killed|parked|reported`, swarm writes) remain valid;
kill/hold transitions are always allowed.

## Negative Knowledge & derived confidence

Disproven hypotheses are remembered, not just discarded (`negative_knowledge[]`
above; board kills with reasons are the durable record). Before generating a
task, the Prompt Engineer checks it: same claim disproven → do not re-run
unless the recorded `retest_condition` now holds — then spawn a new linked
lead referencing the old one.

Confidence is **derived by the CSO**, never self-assigned by specialists:
`confidence_factors` (reproducible, independently_confirmed,
evidence_complete, impact_demonstrated, contradictory_evidence,
scope_certain) are set from gate outcomes; contradictory evidence caps the
derived level regardless of the rest. Confidence is kept separate from
severity — a high-impact hypothesis can remain low-confidence and unpromoted.

## Global budget coordination (shared by both lanes)

There is no coordinator daemon: `bb-stack.json` `budget` is the coordinator
of record. Lane A (`swarm.py --workers/--max-leads`) and Lane B (subagent
fan-out) both draw on the same caps: agent concurrency, per-host request
budget (`spent_by_host` updated by the CSO as results land — four agents
each obeying a private limit must not collectively exceed the shared one),
per-lead research budget (time/requests/retries), task idempotency keys
(re-issuing a task id returns its existing output; duplicate hypotheses are
detected against open hypotheses + Negative Knowledge before spawn).

## Loop stop condition & model record

The CSO evaluates exit after every iteration from `loop` counters — exit
when ANY holds (record `loop.stop_reason`, surface it in the receipt):
(1) `new_leads_history` ends with two consecutive 0s; (2) coverage complete
— every surface-implied `hunt-*` class invoked ≥once and zero untriaged
leads; (3) ≥90% of any run ceiling consumed (`max_leads`, per-host budget,
time/token cap). Per-lead: `attempt_count ≥ 3` parks that lead.

`models` records which model played each role; `single_model_run=true`
when finder and challengers shared one model — weaker evidence, flagged in
the receipt rather than hidden. Current default: **no agent carries a
`model:` pin** — every role inherits the session model, so
`single_model_run` is `true` unless a run explicitly pins the proxy's bare
aliases (`opus`/`haiku`) after probe-verifying the harness binds them.
Never assume Anthropic endpoint ids exist on a third-party provider.

Stale sweeps append to `stale_events[]` (task, action, minutes silent, by).
Worker heartbeat = `heartbeat_at` refreshed on each output/touch; the
checker (`agent_lifecycle.py`) compares against `now` with per-status
thresholds (running >30m, queued >60m, attempts ≥3 → park).

## Lead board (existing, extended)

```bash
python3 bughunter/tools/lead_board.py ingest <target> --recon-dir recon/<target>
python3 bughunter/tools/lead_board.py show   <target> --new
python3 bughunter/tools/lead_board.py next   <target>
python3 bughunter/tools/lead_board.py touch  <target> <lead_id> --status <state-machine status> --note "…" [--actor bb-qa]
python3 bughunter/tools/lead_board.py add    <target> --skill hunt-idor --evidence "…" [--signal "…"] [--priority high|med|low] [--finding-id F-001] [--hypothesis "…"] [--owner bb-scout] [--discovered-from L-..] [--related-to L-..,L-..]
```

Statuses follow the state machine above (legacy `investigating|killed|parked|reported`
still valid; `verified` is written by the swarm lane). Kill reasons are
mandatory on `touch --status killed` — a kill without a reason will be
re-investigated, and becomes a Negative Knowledge record.
