# bb-stack departments — routing table

One public interface (`/bb-stack`, alias `/bugbounty`). Departments below are
internal. Spawn dynamically: the target's shape and live discoveries decide
the cast, never a fixed roster.

## The company line (five levels, one accountable seat each)

```
CEO  bb-ceo ── Manager bb-manager ── Team Lead bb-teamlead ── Employees bb-spec-*
                                     └─ staff: recon, identity, app-intel, adversary,
                                        blue, qa, evidence-auditor, chainer, writer
```

| Level | Seat | Owns | May | Never |
|---|---|---|---|---|
| 1 | `bb-cso` (canonical; `bb-ceo` alias stub) | contract, budget, final sign-off, hiring/firing | promote/reject/kill, set stop_reason | hunt, touch a target, submit |
| 2 | `bb-manager` | divisions, gate routing, stale sweep (state file is CSO-owned) | dispatch divisions, route claims, recommend retire | sign off a finding, hunt |
| 3 | `bb-teamlead` | one division's specialists + evidence bar | write task prompts, reject weak claims, reproduce to QC | promote, widen scope |
| 4 | `bb-spec-*` | one lead, one vuln class | test, claim with control, clear | self-promote, touch other classes' scope |
| staff | departments below | their function | see rows | claimed-vuln authority |

A finding's status is signed only at level 1. Level 4 never marks its own work
validated; levels 1–3 never produce a claim of their own.

## Departments

| # | Department | Agent / lane | Skill / tooling | Receives | Publishes |
|---|---|---|---|---|---|
| 0 | Orchestration (CEO) | `bb-cso` or `bb-ceo` | this skill, `lead_board.py` | operator request, scope snapshot | task assignments, final status approvals, receipt |
| 0a | Management | `bb-manager` | `lead_board.py`, `agent_lifecycle.py`, state file | CEO division plan | division dispatch, gate routing, iteration status |
| 0b | Team Lead | `bb-teamlead` | `task-prompt-template.md`, `tools/skill_picker.py` | a division + its leads | task prompts, evidence-bar rejections, escalations |
| 0c | Prompt Engineer (maintainer, not a runtime seat) | `bb-prompt-engineer` | `task-prompt-template.md`, `tools/skill_picker.py` maps | template/picker change requests | maintained template + picker maps. Runtime prompt author is the Team Lead (0b) |
| 0d | Stale Agent Manager | `bb-stale-manager` | `tools/agent_lifecycle.py check` | task registry heartbeats in state | stale verdicts + retire/requeue/park recommendations (CSO executes). Sweep runs first each iteration |
| 1 | Recon | `bb-scout` | `recon_engine.sh`, `lead_board.py ingest` | approved scope list | `recon/<target>/` surface + leads on the board. Never claims bugs |
| 2 | Red Team (specialists) | `bb-spec-*` per division (Lane B); `swarm.py` workers (Lane A) | picker-selected skills (§5b): lead's primary `hunt-*` + ≤2 supporting, chosen by `tools/skill_picker.py`; Burp/browser/Playwright per the class | one lead, one class, A/B roles, scope snapshot, mandatory skill list | `claim` (with control) or `cleared` in the standard output contract |
| 3 | Adversary (disproof) | `bb-adversary` | live target in clean session | a claim | `confirmed \| held \| refuted` |
| 4 | Blue Team | `bb-blue` | `architecture.md` from App Intel | claim + defensive model | `gap \| intended \| inconclusive`, failed control, remediation |
| 5 | QA | `bb-qa` | clean session, findings registry | claim with reproduce steps | `reproduced \| not-reproduced \| blocked`, dup/bound verdict |
| 5b | Evidence Auditor | `bb-evidence-auditor` (read-only by role: runs no live tests, modifies nothing) | bundle + `evidence_integrity.py check` | QA-passed claim + evidence files | `audited \| gaps`: provenance, identity consistency, unsupported statements |
| 5c | Deterministic proof | `verifier.py` + `tools/proof_contracts.py` | class proof contract, evidence integrity sidecar | audited bundle | `PROVEN` only if re-derivation fires AND contract satisfied; else suppressed. CEO alone promotes |
| 6 | Identity & Accounts (Manager's staff) | `bb-identity` | browser MCP or Playwright MCP, browser profiles, email MCP for signup OTPs | operator aliases → roles A/B/org/admin; recon `auth_portals` | provisions accounts BEFORE auth dispatch; role→profile map, ownership map, token vault refs + redacted meta. OTPs read once, never persisted; CAPTCHA → operator handoff with portal/action; no email MCP + OTP → `handoff:email_otp` |
| 7 | App Intelligence | `bb-appintel` | recon output, JS bundles, source if provided | surface + traffic | `recon/<target>/architecture.md`: boundaries, tenancy/authz model, sensitive ops, seeded hypotheses |
| 8 | Threat Intel / RAG | — no agent — | RAG injected with the original request (already implemented upstream); local `hunt-*` skills as fallback knowledge | injected context block | per-task context slices (Prompt Engineer), tagged `UNVALIDATED`. Nothing is retrieved or queried by this stack |
| 9 | Chaining | `bb-chainer` | verified finding + surface map | confirmed-but-low finding | `chain` with per-link proof, or honest `none` |
| 10 | Reporting | `bb-writer` | `verifier.py`, full program policy | verifier-PROVEN findings only | `report.md` only per finding (`validation.json` is written by `validate_core`, filed by the CSO — never by the writer). Refuses uncited claims |

## Employee roster (one per vulnerability class)

| Division | Employee | Skill | Leans on |
|---|---|---|---|
| Injection | `bb-spec-ssrf` | `hunt-ssrf` | Burp Collaborator/Repeater, browser |
| Client-side | `bb-spec-csrf` | `hunt-csrf` | Burp Repeater, browser |
| Access control | `bb-spec-idor` | `hunt-idor` | Burp, browser/Playwright A+B |
| Authentication | `bb-spec-ato` | `hunt-ato`, `hunt-auth-bypass` | browser, Playwright, email |
| Client-side | `bb-spec-xss` | `hunt-xss`, `hunt-dom` | browser, Playwright |
| Injection | `bb-spec-sqli` | `hunt-sqli` | Burp Repeater/Intruder |
| Concurrency | `bb-spec-race` | `hunt-race-condition` | Burp parallel, `swarm.py` |
| Business logic | `bb-spec-logic` | `hunt-business-logic` | browser, Burp Repeater |
| API surface | `bb-spec-apimisconfig` | `hunt-api-misconfig`, `hunt-shadow-api` | Burp, browser |
| Web3 | `bb-spec-chain` | `web3-audit` | local toolchain, read-only RPC |

Additional classes (`hunt-oauth`, `hunt-jwt-crypto`, `hunt-http-smuggling`, …)
still route to the generic `bb-specialist` with the picker-selected skill; the
named employees above are the priority ten.


## Dynamic selection rules

- **Informational/static site:** Recon + a few Red specialists (Lane A is
  usually enough). No Identity, no Blue/QA unless a claim touches authz.
- **Authenticated app:** + Identity (A/B pair) — access-control classes are
  unprovable without a victim account you own. Without accounts, drop
  `hunt-idor`/`hunt-auth-bypass` or stop and create the pair.
- **Multi-tenant SaaS / money / admin surfaces:** full cast — App Intel
  early, Blue + QA gate on every tenant/authz claim.
- **Source code provided:** App Intel reads it first; specialists get
  code-informed hypotheses, still proven only against the live target.
- **Any claim:** bundle pre-gate + adversary + final `validate_core` gate at
  minimum. Blue+QA per the mandatory rule above — challengers by rule, not
  by CSO mood.

## Capability isolation (per-role responsibilities, full tool access)

Every agent is granted **full tool access** via its frontmatter: the `tools:`
field is omitted, so the agent inherits the parent session's tools — the same
behaviour as the built-in `general-purpose` and `Explore` agents. Role
separation is a **convention enforced by the task prompt**, not by withholding
tools. Enumerating a restricted list is deliberately not used: an unknown or
misspelled tool name can void the allowlist, and the agent then spawns with NO
tools (it can only emit text, and a provider without Anthropic's tool format
falls back to raw native syntax the harness reads as zero tool calls).

The one hard invariant is still enforced in code, outside every agent:
`hooks/guard.py` blocks destructive shell writes to findings, recon, scope and
memory, and `validate_core` remains the sole writer of `validation.json`. No
agent widens its own authority; no agent modifies another agent's evidence;
only the CSO changes authoritative lead/finding status.

**Restart note:** plugin agent definitions are read at session start. Body text
reloads live, but a changed `tools` binding needs a Claude Code restart.

| Agent | May | May not (by role convention) |
|---|---|---|
| `bb-cso` | read/write state, create tasks, approve status, execute retire/requeue | hunt/test endpoints |
| `bb-stale-manager` | run lifecycle checker, read heartbeats/outputs | write state, kill tasks directly (recommends to CSO) |
| `bb-prompt-engineer` | read context, write task prompts | execute tests, touch target |
| `bb-scout` | authorized recon tools, write leads | claim vulnerabilities, state changes |
| `bb-specialist` | granted testing tools on its one lead/class | pick targets, chain, report |
| `bb-adversary` | independent live retest in clean session | write files/evidence |
| `bb-blue` | read architecture + claims, analysis | write, re-run exploits |
| `bb-qa` | reproduction tools, own QA accounts | write evidence files, judge intent |
| `bb-evidence-auditor` | read evidence files (role convention: full tools inherited, must not use them to live-test or modify evidence) | live-test anything, modify evidence |
| `bb-identity` | browser profiles, email-MCP OTP reads | persist secrets, share profiles |
| `bb-appintel` | read recon/source, write `architecture.md` | claim bugs |
| `bb-chainer` | test chain links on verified findings | start from unproven findings |
| `bb-writer` | read verified findings, write report bundle | test, invent, use unverified claims |

## Session vault (auth testing)

Extracted session material lives ONLY in `recon/<target>/sessions/<role>.env`
(gitignored with `recon/`, restrictive permissions), `KEY=value` lines
loadable by `bughunter/tools/credential_store.py`:

```
ATTACKER_A_COOKIE_HEADER=...
ATTACKER_A_ACCESS_TOKEN=...
ATTACKER_A_REFRESH_TOKEN=...
ATTACKER_A_ID_TOKEN=...
```

Rules: passwords never vaulted; values never enter `bb-stack.json`, task
prompts, outputs, reports, or logs (state holds `vault_ref` + redacted
meta: keys present, exp/iss/scopes, sha256 fingerprint prefix). Specialists
consume by env-var name — curl expands locally (`Authorization: Bearer
$ATTACKER_A_ACCESS_TOKEN` never echoed), Burp receives the short-lived
access token only, Playwright imports the cookie jar/storage state.
Refresh rotation is owned by Identity/Manager; an expired vault entry is
`blocked:session_expired` back to the Manager, never a specialist-side
refresh with the raw refresh token pasted around.

## Lane A vs Lane B

- **Lane A (`swarm.py`)** — deterministic detectors, verifier-gated in
  isolated sessions, no LLM. Cheap, repeatable, covers board leads at volume.
- **Lane B (subagents, background-first)** — Team Lead writes the task
  prompt to `outputs/<task-id>.md` (dispatch artifact incl. §5b picker skills);
  Manager spawns background workers pointing at the file; workers load skills,
  heartbeat, write only their output JSON. Manager plans/routes meanwhile;
  concurrency cap includes background workers. Needed for authenticated,
  multi-step, or judgment-heavy work Lane A parks. No-async harnesses:
  sequential waves.

The CSO chooses per lead and records the lane in the task output. A lead
parked by Lane A for "needs authenticated input" is a Lane B / Identity task,
not a dead end.

## Gate order (a claim may only be demoted or killed, never promoted by opinion)

Manager assigns claim → `bb-validator` coordinates: verifier.py bundle
pre-gate (free; kills REFUTED/UNPROVEN before any agent spend) → adversary
→ Blue → QA → Evidence Auditor → `validate_core` final gate (oracle **and**
class proof contract) → Validator verdict to Manager → **CSO full-policy
check + bounty recommendation + approval** → chainer (held/low only,
re-gate) → writer → human submit.

**Mandatory reviewers (hard rule):** Blue + QA mandatory iff class ∈
{idor/bola, auth-bypass, ato, cors, csrf, business-logic, race-condition}
or surface tagged tenancy/money/privilege. Evidence Auditor mandatory on
every claim reaching the final gate. Challengers (adversary/Blue/QA/Auditor)
run a different model than the finder where selectable; single-model runs
are flagged in the receipt (`single_model_run`). Consensus is not proof.
Confidence to the CSO is *derived* (reproducibility / independent
confirmation / evidence completeness / impact / contradiction / scope
certainty) — never a specialist's self-assigned score.
