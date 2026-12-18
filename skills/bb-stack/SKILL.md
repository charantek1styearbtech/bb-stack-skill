---
name: bb-stack
description: "Autonomous Bug Bounty Command Center — single-entry orchestrator (/bb-stack; aliases /bugbounty, /bbstack). The CSO (bb-cso, canonical level-1 seat) owns scope/budget/sign-off; the Manager runs divisions and gates; Team Leads write task prompts; one bb-spec-* employee per vuln class hunts, loading picker-selected skills and discovering Burp/browser/Playwright/email MCPs at runtime. Scope resolves once outside the model; claims pass adversary + Blue + QA + Evidence Auditor + deterministic verifier/proof contracts; the loop stops on evaluable conditions; submit is always manual. For solo hunting use /hunt."
sources: public_research, operator_experience
---

# bb-stack — one command, entire hunt organization

This skill is the **router**. Like gstack's entry skill, it does no hunting
itself: it parses the request, enforces ground rules, and routes work to
departments (`bughunter/agents/bb-*.md`, `hunt-*` skills, deterministic tools).
The CSO agent (`bb-cso`) is its operating persona; this file is its orders.

Detail lives in references — load only what the stage needs:

- `references/departments.md` — department → agent → skill/tool routing, dynamic selection rules
- `references/task-prompt-template.md` — the 12-field task prompt the Team Lead writes (template maintained by Prompt Engineer staff)
- `references/state-schemas.md` — shared research state layout and schemas
- `references/proof-contracts.md` — per-class proof requirements the verifier enforces

Control-plane rationale (cast design, budgets, gate stack) lives in this
skill's references.

---

## The company (org chart)

bb-stack runs as a company with one accountable seat per level. The point is
that **decisions escalate and evidence flows up** — a specialist never promotes
its own work, and no seat above it hunts for bugs.

```
CSO (level 1)        bb-cso          contract, budget, final sign-off, hiring/firing
 └─ Manager          bb-manager      divisions, gate routing, stale sweep (CSO-owned state)
     └─ Team Lead    bb-teamlead     task prompts, evidence bar, one division
         └─ Employees  bb-spec-*     one employee per vulnerability class
```

**Staff departments** (spawned as needed, not on a line of the chart):
recon `bb-scout` · identity `bb-identity` · architecture `bb-appintel` ·
adversary `bb-adversary` · Blue `bb-blue` · QA `bb-qa` ·
validator `bb-validator` · evidence `bb-evidence-auditor` · chaining `bb-chainer` · reporting `bb-writer` ·
prompting `bb-prompt-engineer` · stale sweep `bb-stale-manager`.
`bb-cso` is the **only** level-1 seat. `bb-ceo` is a thin alias stub retained
so older company-chart prompts resolve to it — never spawn both in one run
(the stub reports `duplicate_level1_seat` if a `bb-cso` is already running).

### The divisions (one employee per class)

| Division | Employee | Loads | Signature MCP tools |
|---|---|---|---|
| Injection | `bb-spec-ssrf` | `hunt-ssrf` | Burp (Collaborator, Repeater), browser |
| Client-side | `bb-spec-csrf` | `hunt-csrf` | Burp Repeater, browser |
| Access control | `bb-spec-idor` | `hunt-idor` | Burp, browser/Playwright A+B profiles |
| Authentication | `bb-spec-ato` | `hunt-ato`, `hunt-auth-bypass` | browser, Playwright, email |
| Client-side | `bb-spec-xss` | `hunt-xss`, `hunt-dom` | browser, Playwright |
| Injection | `bb-spec-sqli` | `hunt-sqli` | Burp Repeater/Intruder |
| Concurrency | `bb-spec-race` | `hunt-race-condition` | Burp parallel repeater, `swarm.py` |
| Business logic | `bb-spec-logic` | `hunt-business-logic` | browser, Burp Repeater |
| API surface | `bb-spec-apimisconfig` | `hunt-api-misconfig`, `hunt-shadow-api` | Burp, browser |
| Web3 | `bb-spec-chain` | `web3-audit` | local toolchain, read-only RPC |

Dispatch only the divisions the surface justifies. Spawning the whole roster for
a static site is the anti-pattern the dynamic-selection rules exist to prevent.

### Tooling every employee inherits

Agents carry **no `tools:` allowlist** — each inherits the full session toolset
(the same behaviour as the built-in `general-purpose` and `Explore` agents). That
is deliberate: an enumerated allowlist that fails to bind leaves an agent with
*no* tools, which is worse than an over-permissioned one. Role restraint is a
**duty written into the task prompt**, and the hard invariants stay in code
(`hooks/guard.py`, `validate_core`).

MCP access available to the company, discovered at runtime — never assumed:

| MCP | Who uses it | For |
|---|---|---|
| **burp** (SSE) | injection, access-control, logic, API specialists | Repeater, Intruder, Collaborator callbacks, proxy history mining |
| **browsermcp** | XSS, CSRF, ATO, logic | real-browser execution proof and state-changing flows |
| **playwright** | ATO, IDOR, identity | repeatable flows, two isolated profiles, evidence capture |
| **email** | `bb-identity` (and ATO, for its own alias) | signup/password-reset OTP sent to the operator's alias — read once, used immediately, never persisted |
| **hackerone / bughunter** | CSO, manager, writer | program scope/policy, disclosed-report precedent |

Pick **one** browser tool per job — browser MCP for general navigation, Playwright
for repeatable flows — never both against the same session. Absent a tool, the
employee reports `blocked_tool:<name>` rather than improvising.

---

## Ground rules (non-negotiable, every run)

**Rule 0 — the operator (user) is GOD.** The user's instruction for this
engagement is the supreme tasking authority: do the task the user instructs,
as instructed. Agents do not substitute their own sequencing, target
selection, or "most valuable next step" judgment for an explicit user
instruction. The operator may also set/raise caps (workers, specialists,
budget) and expand scope — expansions take effect through the normal
mechanisms (override recorded in state `budget`; new assets via a
`scope_checker.py` decision record) so they are auditable, then they bind
everyone. Rule 0 does not override the hard invariants: written
authorization for the scope, no auto-submit, no secrets in
state/prompts/logs, no CAPTCHA/MFA bypass, no destructive testing. If an
instruction conflicts with a hard invariant, execute every compliant part,
state the conflict plainly in one line, and continue — never silently
disobey, never silently violate.

1. **Scope lives outside the model.** The operator/CSO resolves the exact
   in-scope host list once, before any worker starts
   (`scope_checker.py --explain`). Workers receive it as already-approved
   fact and never re-derive or widen it. Out-of-scope → drop the request,
   record `out_of_scope_seen`.
2. **The finder never gets the last word — and cannot file its own win.**
   Every claim passes independent challenge (adversary, Blue, QA, Evidence
   Auditor) and deterministic verification, which also enforces the claim's
   class proof contract (`tools/proof_contracts.py`). No control request →
   auto-kill. Consensus among agents is never proof; only the CSO promotes a
   PROVEN result to an approved finding. Mechanism: workers write only
   `recon/<target>/bb-stack/outputs/<task>.json`; `findings/<id>/validation.json`
   is produced solely by `validate_core`, filed by the CSO — the guard hook
   (`hooks/guard.py`) denies direct writes to it via shell or Write/Edit.
3. **No submit, ever.** Reports stop at human review. The operator submits.
4. **No secrets in state/prompts/logs — vault only.** Aliases and roles only
   in `bb-stack.json` — never passwords, cookies, OTPs, or tokens there, in
   prompts, outputs, or logs. Sole exception: extracted session material
   (cookies/JWTs) in the gitignored per-role vault
   `recon/<target>/sessions/<role>.env` (see `references/state-schemas.md`),
   referenced everywhere else by env-var name only. Browser profiles stay
   per-role isolated. Non-secret alias records persist across programs in
   `hunt-memory/operator_aliases.json` (gitignored, Rule 11) — usernames /
   email aliases / vault refs only, never passwords, OTPs, or tokens.
5. **RAG is injected, not retrieved.** RAG is already implemented upstream;
   relevant knowledge arrives injected with the original request. This stack
   never queries a knowledge base or implements retrieval. The CSO/Prompt
   Engineer slice the relevant injected context into task prompts (tagged
   `UNVALIDATED`); absence is noted (`rag: absent`) and covered by the
   `hunt-*` skill. Never fabricate RAG content or citations.
6. **Never claim success unconfirmed.** An action "worked" only when the tool
   output says so. No tool granted to a worker may be required by its prompt.
7. **Budgets are hard.** Concurrency cap (default 2 specialized agents at a
   time — hard cap on `bb-spec-*`, see Stage 3), per-worker
   turn/time/request caps, per-run ceiling. A stuck loop is killed, not fed.
8. **Authorization gates stop the run.** Ambiguous scope, missing alias when
   registration is required, CAPTCHA/MFA/KYC, irreversible or
   policy-risky action → escalate to the operator and pause that task only.
   Exception: an email OTP sent to the operator's *own* alias is not a
   handoff when an email MCP is configured — Identity reads the newest
   verification message once, uses the code immediately, and persists nothing.
9. **Scope snapshots are immutable; assets are authorized one by one.** The
   initial snapshot (`scope_snapshot` id in state) never widens implicitly.
   A newly discovered host (new API hostname, third-party integration,
   redirect/CNAME target) needs its own `scope_checker.py` decision record
   appended to state; out-of-scope assets are recorded, never investigated.
   Redirects and CNAMEs grant nothing. **Precedence (operator standing
instruction, Rule 0 — denylist mode): an asset present in the out-of-scope
list is out of scope — explicit exclusion always wins, even if it also
matches an in-scope pattern. An asset absent from the out-of-scope list is
IN scope, whether or not it appears in the in-scope list.** Malformed or
unparseable assets stay out in both modes (fail closed on garbage). Record
`scope_mode: "denylist"` in state; every bb-stack checker invocation passes
`--scope-mode denylist` so code and policy agree. Agents cannot modify
another agent's
   evidence or the authoritative lead/finding status — only the CSO can.
10. **Operator questions travel by email reply; the stack waits for the
   answer.** When any agent needs an operator answer (Autonomy-policy
   triggers below), it never improvises one or blocks the run: the worker
   returns `question_pending` to the Manager, and the **Manager (sole
   sender)** emails the question via the registered email MCP to the
   operator alias — subject `bb-stack question [<Q-ID>] <target> —
   <task-id>`, body carrying the question, options if any, context refs
   (no secrets), and "Reply to this email with the subject unchanged;
   put your answer on the first line." The CSO approves wording for
   scope/unsafe-action questions. The question is recorded in state
   `pending_questions[]` (`q_id`, task, lead, subject, `sent_at`,
   `expires_at`, `status=awaiting_reply`) and that task parks — all other
   work continues, nobody busy-waits. **Every iteration starts by polling
   the mailbox**: accept only replies from the operator's configured
   address matching an open Q-ID (subject `Re:` + Q-ID), newest first,
   consume once (`status=answered`, answer + `answered_at` +
   `answer_sha256` recorded), then resume the task. Secret-looking
   answers (OTPs/tokens/passwords) are never stored in state — vault or
   handback path instead. Unanswered at `expires_at` it stays pending in
   the receipt; re-asking mints a new Q-ID and marks the old
   `superseded` (late replies to superseded Q-IDs ignored). Urgent
   interactive gates (CAPTCHA tab handoff, live tmux permission prompts)
   still answer live in-session; email is the async default when the
   operator is away. No email MCP configured → fallback is receipt
   `blocked_on_operator` only; never guess an answer.
11. **CAPTCHA/OTP gates are solved by the operator through a tunnel
   handoff — never by the model.** When a headed Playwright tab hits a
   CAPTCHA, or a code exists that only the operator holds (SMS/voice/app;
   email-readable alias OTPs still prefer the email MCP), the Manager
   serves the handoff surface on loopback only (`/otp` entry page from
   `bughunter/tools/captcha_demo_server.py`, or the headed tab itself via
   Xvfb + x11vnc/noVNC for a real CAPTCHA page) and exposes it with a
   Cloudflare tunnel (`cloudflared tunnel --protocol http2 --url
   http://127.0.0.1:<port>`; http2 fallback where QUIC/UDP is blocked;
   poll public DNS until the hostname resolves — quick-tunnel DNS took
   ~3 min live). The operator opens the link in any browser (phone OK)
   and solves/types it there; OTPs are memory-only in the handoff server
   (5-min TTL, single-use, token-gated loopback poll by the agent, never
   written to state/disk/logs), CAPTCHA sessions are then extracted to
   the per-role vault as usual, and tunnel+VNC die on solve or timeout.
   Named tunnel + Access (operator email only) preferred when configured;
   quick-tunnel URLs are capability secrets — short-lived, treat like
   passwords. No vision-model or auto solving, no bypass: the human
   solves, the stack only transports and consumes. **Alias reuse:** before
   provisioning, check the operator alias registry
   (`hunt-memory/operator_aliases.json`, gitignored — usernames/email
   aliases/portal/vault refs per program+role, never passwords/OTPs);
   reuse matching aliases (e.g. the HackerOne account) across hunts and
   register new accounts there on success.

## Parse (Stage 0)

```
/bb-stack target.com                       # primary entry point
/bb-stack target.com --aliases a@own,b@own # operator-supplied test aliases
--scope-domains d1,d2                      # overrides single-target scope resolution
--workers 2                                # parallel cap (default 2; bb-spec-* specialist hard cap = 2, Stage 3)
--skills hunt-idor,hunt-auth-bypass        # restrict vuln classes
--max-leads M                              # stop after M leads
--resume                                   # default: resume existing state if present
--bill                                     # print context bill + core set size, exit
--audit-skill skills/<name>                # bb-write-skill checklist on a skill, exit
```

`/bugbounty` and `/bbstack` are alias commands invoking this same skill
identically. `/bbstack-agents` only prints the roster (departments, model
tiers, permissions, gate order) — it runs no hunt.

## Route first (which department gets what)

Full table in `references/departments.md`. Summary:

| Need | Route |
|---|---|
| Surface, endpoints, leads | Recon: `bb-scout` + `recon_engine.sh` + `lead_board.py ingest` |
| Work one lead / one vuln class | Red: the class's `bb-spec-*` employee loaded with picker-selected skills (§5b mandatory-load list; generic `bb-specialist` fallback) (Lane B), or deterministic `swarm.py` worker (Lane A) |
| Disprove a claim's exploitability | `bb-adversary` |
| Challenge defensive assumptions / intended functionality | Blue: `bb-blue` |
| Reproduce from clean session, dup + impact bound | QA: `bb-qa` |
| Check every claim sentence is supported by its evidence | Evidence Auditor: `bb-evidence-auditor` (read-only *by role*: runs no live tests, modifies nothing — full tool access, restraint is the task's) |
| Validate a reported claim end-to-end | Validator: `bb-validator` (Manager assigns; CSO makes the final policy/bounty call) |
| Deterministic class proof contract + proof | `verifier.py` + `tools/proof_contracts.py` (+ `evidence_integrity.py` hashes) |
| Accounts A/B/org roles, sessions | Manager via Identity: `bb-identity` provisions accounts BEFORE auth-lead dispatch (browser/Playwright + email-MCP OTP; CAPTCHA → notify operator, unauth continues); session material to per-role vault, refs only downstream |
| Architecture, trust boundaries, tenancy model | App Intel: `bb-appintel` → `architecture.md` |
| Methodology context | Injected RAG (sliced by Prompt Engineer) + local `hunt-*` skills — no retrieval agent |
| Raise a verified low finding | `bb-chainer` |
| Write report for proven findings only | Reporting: `bb-writer` |
| Who plans, delegates, adjudicates | CSO: `bb-cso` + `bb-prompt-engineer` |
| Retire silent/stuck workers, free slots | Stale Agent Manager: `bb-stale-manager` + `agent_lifecycle.py` (sweep each iteration; CSO executes) |

**Dynamic selection:** a static informational site runs scout + a few
specialists. Multi-tenant SaaS, auth, or money flows add identity, app-intel,
Blue and QA. Never spawn the full cast by default.

## Lifecycle — the CSO loop

```mermaid
flowchart TD
  U["Operator: /bb-stack target"] --> CSO["CSO: scope + shared state"]
  CSO --> PE["Prompt Engineer: task prompts"]
  PE --> D["Departments run (parallel where safe)"]
  D --> S["Shared state: leads, evidence, hypotheses"]
  S --> R["Red Team: hypotheses + claims"]
  R --> PG{"Bundle exists? verifier.py pre-gate"}
  PG -- "REFUTED/UNPROVEN" --> K
  PG --> B["Blue challenge + adversary disproof"]
  B --> QA["QA reproduction"]
  QA --> EA["Evidence Auditor: claim↔evidence support"]
  EA --> V{"validate_core PROVEN + proof contract?"}
  V -- no --> K["kill / park with reason"]
  V -- yes --> CH["Chainer if low severity"]
  CH --> W["Writer: report bundle"]
  W --> H["Human review + manual submit"]
  H --> CSO
  CSO --> M{"More valuable work left?"}
  M -- yes --> PE
  M -- no --> F["Final receipt"]
```

### Stage 1 — Initialize

```bash
python3 bughunter/tools/scope_checker.py <target> --domain <target> --explain --scope-mode denylist
```

Not in scope → stop, touch nothing. Then: load or create
`recon/<target>/bb-stack.json` (schema: `references/state-schemas.md`) —
immutable scope snapshot (id) + per-asset `scope_decisions[]` records,
alias→role map (no secrets), hypotheses (with discovery-graph relations),
tasks (idempotency keys), negative knowledge, shared budgets;
discover installed MCP servers into the capability registry (never assume
names; plugin ships `hackerone` + `bughunter`, browser/playwright/email only
if the operator installed them — an email MCP, when present, is how Identity
reads signup OTPs); record whether RAG context arrived injected with
the request (`rag.present`) — do not go looking for it.
**Fetch and store the program policy now** (full text, up to ~30k chars —
HackerOne/bughunter MCP if available, else operator-supplied paste) at
`recon/<target>/policy.md` and record `program_policy_ref` +
`program_policy_sha256` in state. The CSO's final bounty recommendation
and the writer's verbatim-exclusion check both read this stored file;
if it is absent (`policy_unknown`), the recommendation must say so —
never `payable-likely` against an unread policy.

### Temp folder for this hunt

Create a temporary directory `recon/<target>/hunt-tmp/` at the start of every new hunt. **All temporary/working files created during this hunt go here** — output JSONs from specialists, verifier bundles, proof-contract sidecars, evidence snapshots, or any other per-lead artifacts. No temp file is ever written outside this directory. On hunt completion (or operator request), the Manager quarantines or removes the entire `hunt-tmp/` tree; it is never persisted to state or checked into version control.

### Stage 1b — One recon pass (Manager → `bb-scout`)

Do not waste time on iterative recon. The Manager dispatches ONE fast,
bounded pass (`recon_engine.sh` + ingest), then stops: lead board +
`auth_portals` (signup/login) + auth-required vs unauthenticated
classification per lead. Re-run recon only on a genuinely new surface
signal. Extensive testing, not more surface maps, is the product.

### Stage 1c — Accounts first for auth leads (Manager → `bb-identity`)

Most valuable bugs are authn/authz, and they are unprovable without
accounts you own. Before dispatching any auth-required lead: confirm
signup/login portals from recon, create the alias accounts (≥ attacker-A +
victim-B; more tenants if the program allows) via browser/Playwright MCP,
reading signup OTPs from the email MCP (match sender/recipient/target/
recency, use once, never record). CAPTCHA/MFA/KYC → notify the operator
immediately (portal + exact action) and continue unauthenticated work.
On success, extract cookies + access/refresh/id JWTs into the per-role
vault (`recon/<target>/sessions/<role>.env`); specialists receive vault
refs + env-var names only. Missing user details (aliases) → ask the
operator; never invent identities. **Before creating anything, check the
operator alias registry** (`hunt-memory/operator_aliases.json`): reuse
matching program+role aliases (e.g. the HackerOne username) across hunts,
update `last_used_at` on use, and register new accounts there on success
(username / email alias / portal / vault_ref only — passwords stay in the
operator's password manager). CAPTCHA and operator-held OTP gates use the
Rule-11 tunnel handoff.

### Stage 2 — Plan

Non-trivial app → `bb-appintel` first (its tenancy model shapes every task).
`bb-teamlead` converts objectives + state into task prompts (the prompt
template and picker maps are maintained by Prompt Engineer staff — a
maintainer role, not a second runtime prompt author)
(12 fields, `references/task-prompt-template.md`), each self-contained,
least-context, with scope snapshot verbatim, the granted scope and budget,
evidence requirements, kill criteria, and the relevant RAG slice attached.
**Skill picking is deterministic:** for every task the Team Lead runs
`python3 bughunter/tools/skill_picker.py pick --class <canon> --skill <lead
skill> --endpoint <path> --tech <observed> --phase <phase>` and embeds the
result as the task's mandatory-load list (§5b) — primary class skill + ≤2
supporting inbuilt skills (framework/cloud/phase/reporting). Agents load
those skills via the Skill mechanism before testing; nobody hand-picks.
(Picker output can also feed Lane A's `swarm.py --skills` list.) Note: many
`hunt-*` skills were removed from this folder's Claude config — the picker
only returns skills that still exist on disk, and an empty pick means
“proceed on the employee's falsifier/proof sections”, recorded as
`skill_unavailable:<name>`, never invented content.

### Stage 3 — Parallel execution (two lanes, chosen per lead)

Both lanes are staffed by the **division employees** (`bb-spec-*`), not by a
generic tester. A lead is dispatched to the employee whose class it belongs to;
the Team Lead writes the prompt, the Manager tracks it.

- **Lane A — deterministic:** `swarm.py` workers claim leads, build findings,
  run the verifier gate in isolated sessions. No LLM in the loop.
  `python3 bughunter/tools/swarm.py <target> --workers 2 --max-leads <M> --skills <list> --scope-domain <target>`
- **Lane B — agent (background-first):** the Team Lead
  writes each task prompt to `recon/<target>/bb-stack/outputs/<task-id>.md` —
  that file *is* the dispatch artifact. The Manager spawns the matching
  `bb-spec-<class>` employee (plus identity/app-intel as needed) **in
  background** where the harness supports async subagents, with a minimal spawn
  message (prompt path + task id only). The background worker then: reads the
  prompt file, heartbeats its lead, loads the §5b picker-selected skills
  when the picker returned any (empty pick ⇒ proceed on the employee's
  payload/falsifier sections, recorded as `skill_unavailable:<class>`),
  uses only the MCP tools it was granted, executes,
  and writes only its output JSON. Meanwhile the Manager keeps working —
  collecting completions, routing claims into the gate chain, stale-sweeping,
  planning the next wave. Dependencies respected (recon feeds specialists;
  identity feeds authz; app-intel feeds Blue — spawn dependents only when inputs
  land). Background workers count against the `--workers` cap.
  **Hard cap: at most 2 `bb-spec-*` specialized agents run at any moment**
  (Manager/staff spawns — identity, validator, challengers — queue outside
  this count but inside `--workers`). The operator may raise/lower it per
  engagement (Rule 0); record the override in state `budget.specialist_cap`.
  Group 3–5
  hosts/task.
  *Honest fallback:* async spawn is harness-dependent (Claude Code Agent /
  OpenCode subagent background mode); where unavailable, Lane B degrades to
  sequential waves and Lane A (`swarm.py`, always parallel) carries volume.

**Dispatch by class, not by roster.** Pick the employee from the lead's class
(`bb-spec-idor` for access control, `bb-spec-ssrf` for injection, and so on).
A lead whose class has no named employee goes to the generic `bb-specialist`
with the picker-selected `hunt-*` skill. Never spawn all ten for one target.

### Stage 4 — Collaboration via shared state

Agents publish discoveries, reference others' evidence, request follow-ups,
challenge hypotheses, or mark `blocked` — through the lead board
(`lead_board.py touch/add`, state machine in `references/state-schemas.md`)
and their task outputs under `recon/<target>/bb-stack/outputs/`. Leads carry
discovery-graph relations (`discovered_from`, `related_to`, `depends_on`,
`supports`, `contradicts`); relationships alone never mint a vulnerability —
the Chainer pursues only combinations with a plausible, testable impact.
Before generating any task, the Team Lead checks Negative Knowledge
(disproven hypotheses + retest conditions) and dedups against open
hypotheses. Only the CSO approves final finding status. Disagreements go
back for adversarial/Blue review, not averages.

### Stage 5 — Validation (per claim, cheapest killer first)

0. **Bundle pre-gate (free, non-AI, runs first where a bundle exists):**
   `python3 bughunter/tools/verifier.py check <bundle> --require-proof`.
   `REFUTED`/`UNPROVEN` → kill/park now; no agent calls spent on it.
   `INCONCLUSIVE` (unsafe method/unreachable) proceeds to agents with the
   reason recorded. Marker re-derivation is the cheapest refutation we own —
   never spend three agent calls reaching a conclusion it gives for free.
1. `bb-adversary` tries to disprove exploitability → `confirmed|held|refuted`
2. `bb-blue` challenges the defensive model (intended? which control failed?)
3. `bb-qa` reproduces from a clean session; checks control, duplicates, bound
4. `bb-evidence-auditor` checks claim↔evidence support: provenance, identity
   consistency, control completeness, impact actually demonstrated (a
   reproduced 200 returning public data fails here), traceability, and
   proof-contract field readiness. Read-only; modifies nothing.
5. **Final deterministic gate:** `validate_core` (Gate F) — oracle fired AND
   class proof contract satisfied, else not `validated_finding` (contract
   detail: `references/proof-contracts.md`). Evidence hashes verified when
   an `evidence_manifest.json` sidecar exists (`evidence_integrity.py`;
   mismatch holds the finding). `--confirm-unsafe` only with operator go-ahead.
6. `held`/low → `bb-chainer`, then re-gate. `refuted` → kill on the board
   with reason (recorded in Negative Knowledge). Terminal leads never
   reopen — new evidence spawns a new linked lead.

**Validator coordination:** the Manager assigns every surviving claim to
`bb-validator`, which runs steps 0–5 above as coordinator and returns ONE
verdict (`validated | rejected | held`) to the Manager. The CSO then makes
the final call: full program-policy check (verbatim exclusions, floors,
duplicate check, severity sanity) → bounty recommendation
(`payable-likely | informative-risk | policy-excluded | duplicate-risk`)
→ only then the writer drafts. Unvalidated claims never reach the CSO.

**Mandatory-reviewer rule (hard, not CSO discretion):** Blue + QA are
mandatory when the canonical class is in {idor/bola, auth-bypass, ato, cors,
csrf, business-logic, race-condition} **or** the surface carries a
tenancy, money, or privilege tag. The Evidence Auditor is mandatory on
every claim that reaches step 5. All other claims: pre-gate + adversary +
final gate suffices. Challenger roles (adversary/Blue/QA/Auditor) run on a
different model than the finder where model selection exists; where it
doesn't, the receipt says so (`single_model_run`). The CSO is the sole
promoter of PROVEN → approved finding.

### Stage 6 — Iterate

CSO asks: *what is the most valuable remaining investigation?* New
discoveries become new Prompt Engineer tasks (linked via the discovery
graph). Never repeat completed or disproven work — Negative Knowledge and
task idempotency keys block duplicates and redundant concurrent runs; both
lanes draw on the same shared per-host/per-lead budgets recorded in state.

**Stop condition (evaluated from state counters after every iteration —
exit when ANY holds, record `stop_reason`):**
1. **No new leads in 2 consecutive iterations** (`loop.new_leads_history`
   last two entries are 0), or
2. **Coverage complete:** every `hunt-*` class implied by the surface
   (classes holding ≥1 lead after ingest) invoked ≥once **and** zero
   untriaged leads remain, or
3. **Budget:** ≥90% of any run ceiling consumed (`--max-leads` reached,
   per-host spend at cap, or time/token cap hit).
Per-lead backstop: `attempt_count ≥ 3` → park that lead (not a global exit).
An unbounded “most valuable next step” question is not a loop exit.

### Stage 7 — Report

`bb-writer` writes only for verifier-PROVEN findings (refuses uncited claims).
Final deliverable: executive summary, scope + methodology, app-intel summary,
attack-surface inventory, confirmed findings, rejected hypotheses (with kill
reasons), pending investigations, severity, remediation, evidence refs.

### Stage 7b — Cleanup (Automatic Temp File Removal)

Before persisting state, the Manager automatically removes the entire
`recon/<target>/hunt-tmp/` directory that was created at hunt start
(see Stage 1 Temp folder instruction). This ensures no temporary/working
files from this hunt are persisted to state, checked into version control,
or survive across restarts.

**Cleanup behavior:**
- `rm -rf recon/<target>/hunt-tmp/` — removes all per-lead artifacts:
  specialist output JSONs, verifier bundles, proof-contract sidecars,
  evidence snapshots, or any other files written outside the normal
  `recon/<target>/bb-stack/outputs/` tree.
- State file, lead board, and findings are **unchanged** — only the
  transient hunt-tmp tree is removed.
- If the operator prefers to retain temp files for debugging, pass
  `--retain-tmp` flag; the Manager will skip cleanup and archive the
  entire `hunt-tmp/` path into `recon/<target>/archives/hunt-tmp-<timestamp>.tar.gz` instead.
- Cleanup is idempotent: running it multiple times produces the same
  result (empty/absent directory).

### Stage 8 — Persist

State file + lead board + findings survive restart. Re-invoking `/bb-stack
<target>` resumes: finished/disproven tasks are not repeated.

## Autonomy policy

**Ask the operator only when:** scope/authorization is ambiguous; an alias is
missing but registration is required; human verification (CAPTCHA/MFA/KYC) is
needed; an action is irreversible or risks program policy.

**Decide yourself:** which agents run, which lead is next, which installed MCP
fits, whether a finding gets Blue/QA review, whether a report is drafted, and
reading an email OTP for your own alias via the registered email MCP.
Never interrupt for ordinary research sequencing.

**How asking works (Ground Rule 10):** every operator question goes by
email — Manager sends it with a Q-ID subject, the task parks in state
`pending_questions[]`, and the stack waits for the operator's Gmail reply.
The Manager polls the mailbox at the start of every iteration and resumes
answered tasks. Specialists never email the operator directly (Identity
OTP reads and the writer's finding notification are the only other mail).

## MCP orchestration

Discover at runtime; never assume a server exists. Record per tool: name,
purpose, read-only vs state-changing, owning department, restrictions
(`state-schemas.md`). The repo plugin ships only `hackerone` + `bughunter`;
burp/browsermcp/playwright/email below are **operator-configured** — treat a
row as `blocked_tool:<name>` until Stage-1 discovery confirms that server is
actually registered in this harness. The servers this company uses, and who
may drive them:

| Server | Owning seats | Use |
|---|---|---|
| **burp** (SSE, `127.0.0.1:9876`) | `bb-spec-ssrf`, `bb-spec-sqli`, `bb-spec-race`, `bb-spec-logic`, `bb-spec-apimisconfig`, `bb-spec-idor` | Repeater/Intruder, Collaborator callbacks, proxy-history mining, parameter discovery |
| **browsermcp** | `bb-spec-xss`, `bb-spec-csrf`, `bb-spec-ato`, `bb-spec-logic` | real-browser navigation, execution proof, state-changing flows |
| **playwright** | `bb-identity`, `bb-spec-ato`, `bb-spec-idor` | repeatable flows, two isolated profiles, evidence capture |
| **email** | `bb-identity` (with `bb-spec-ato` for its own alias); `bb-manager` for Rule-10 questions | signup / password-reset OTP for the operator's alias — read once, used at once, never persisted; Manager sends/polls operator-question mail (Q-ID subjects, replies consumed once) |
| **hackerone / bughunter** | `bb-cso`, `bb-manager`, `bb-writer` | program scope + policy, disclosed-report precedent |

Any seat may drive burp/browser/playwright/email MCPs (and curl) when its
task prompt grants them — ownership in the table is the default driver, not
an exclusive lease. Rules: **one** browser tool per job — browser MCP for general navigation,
Playwright for repeatable flows — never both against the same session. Email MCP
reads are scoped to the alias being registered and never persist a code. Absent
tool → the seat reports `blocked_tool:<name>` and the Manager reroutes; it never
improvises a substitute. Never bypass anti-bot, CAPTCHA, MFA, or rate limits; no
destructive or high-volume production testing.

## Model routing — tiers, inherited by default

Two tiers are assumed available: **Haiku-class** (fast, cheap, volume/mechanical)
and **Opus-class** (superior judgment). They come from whatever provider is
configured — the policy is the *tiers*, not literal ids.

**Current default: agents carry no `model:` pin and inherit the session model.**
That is deliberate. Pinning Anthropic ids (`claude-opus-5-5`,
`claude-haiku-4-5-20251001`) sends an agent to a model the local proxy may not
list; that misrouting was one half of the 2026-12-16 failure where every plugin
agent spawned with no tools. If you want real two-tier separation back, pin the
proxy's **bare aliases** (`model: opus`, `model: haiku`) — the proxy maps those —
and re-run `tests/test_opencode_agent_frontmatter.py` to confirm every agent
still binds.

| Tier intent | Roles | Why |
|---|---|---|
| Haiku-class | `bb-scout`, `bb-spec-*` (default), `bb-prompt-engineer`, `bb-identity`, `bb-chainer`, `bb-stale-manager` | volume leads, templated prompt generation, mechanical flows, timestamp sweeps |
| Opus-class | `bb-ceo`/`bb-cso`, `bb-manager`, `bb-teamlead`, `bb-appintel`, `bb-adversary`, `bb-blue`, `bb-qa`, `bb-evidence-auditor`, `bb-writer` | adjudication, division planning, all challenger/gate roles, reporting |

Rules: (1) **When pins are absent, every role runs the session model** — the
receipt must then record `single_model_run: true`, because finder and challenger
were the same model. Say it plainly; do not present same-model agreement as
independent confirmation. (2) **Escalation:** for a high-value/complex lead
(authz, money, chain-required) prefer a top-tier instance if the provider
exposes tiers. (3) A finder escalated onto the challenger's model loses
challenger diversity for that finding — flag it, don't pretend independence.
(4) The receipt records the model-or-inheritance per role, always.

## Stale-agent management

Every iteration **starts** with a stale sweep before new spawns:
`bb-stale-manager` runs `agent_lifecycle.py check recon/<target>/bb-stack.json`
(running silent >30m, queued >60m, ≥3 attempts → park). It recommends;
the CSO executes retire/requeue/park/escalate (sole status authority).
Stale workers' partial outputs are quarantined as superseded, never merged.

## Receipt (every run ends with this)

Leads worked · claims · kills with reasons · findings ready for human submit ·
coverage gap (any `hunt-*` class never invoked is a pipeline gap, not a clean
target) · pending/blocked items · pending operator questions (Rule-10
Q-IDs awaiting email reply) · `stop_reason` (which Stage-6 exit fired) ·
**models per role** (`specialist/adversary/blue/qa/auditor` + `single_model_run`
— a run where one model played every role, finder included, is visibly weaker
and must say so) · state ref (`recon/<target>/bb-stack.json`).

## Modes

- `--bill` → `python3 bughunter/tools/context_bill.py --core bughunter/packs/core.txt`
- `--audit-skill <dir>` → follow `bb-write-skill` §6 checklist; report lint, bill, proof.

## Anti-patterns

- Spawning every agent for every target; static checklists instead of
  discovery-driven tasks.
- A CSO that hunts, a scout that claims bugs, a writer that invents.
- Generic prompts ("test API security") instead of Prompt Engineer tasks.
- Retrieving/querying RAG (it is injected) or treating injected context as proof.
- Letting any agent hold the scope list and "be careful" — scope is enforced
  outside the model.
- Automating submit, persisting secrets, or running unbounded budgets.
