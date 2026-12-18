---
name: bb-stack
description: "Autonomous Bug Bounty Command Center — single entry point. Resolves scope once, resumes/creates shared state, discovers MCPs, generates tasks via the Prompt Engineer, fans departments out dynamically (recon, red specialists, blue, QA, identity, app-intel), gates claims through adversary + verifier, loops on discoveries, and stops before submit for human review. RAG arrives injected with the request; nothing here retrieves it. Usage: /bb-stack target.com | /bb-stack target.com --aliases a@own,b@own --workers 4 --skills hunt-idor,hunt-auth-bypass | /bb-stack --bill | /bb-stack --audit-skill skills/<name>. Alias: /bugbounty. Solo hunting: /hunt."
---

# /bb-stack

Invoke the **`bb-stack` skill** and run its lifecycle as CSO (`bb-cso`).
This command is only the entry point — the skill owns ground rules, stages,
routing, gates, and receipt. Solo hunting stays `/hunt`; orchestration theory
stays `bb-agent-stack`.

**Engagement frame — state once, then proceed.** Invoking `/bb-stack` asserts
the operator holds written authorization for the named scope. Work stays
inside it; an out-of-scope host stops that task, never widens scope. The
deliverable is a reproducible, remediable finding. Submit is always manual.

## parse

```
target.com                           target (required, unless a mode below)
--aliases a@own,b@own                operator-supplied test-account aliases (roles A/B/org…)
--scope-domains d1,d2                override single-target scope resolution
--workers N                          parallel cap (default 2; bb-spec-* specialists hard-capped at 2 at a time)
--skills hunt-a,hunt-b               restrict vuln classes
--max-leads M                        stop after M leads
--resume                             resume recon/<target>/bb-stack.json if present (default behavior)
--bill                               print context bill + core set size, exit
--audit-skill skills/<name>          run bb-write-skill checklist on a skill, exit
```

## run (skill stages 1–8, summary — skill file is authoritative)

1. **Scope gate (mandatory, before anything):**
   `python3 bughunter/tools/scope_checker.py <target> --domain <target> --explain --scope-mode denylist`
   Not in scope → stop. No exceptions. Resolution happens once here; workers
   inherit the approved list as fact.
2. **State + discovery:** load/create `recon/<target>/bb-stack.json`
   (schema: `skills/bb-stack/references/state-schemas.md`); discover installed
   MCPs into the capability registry; note `rag.present` from context injected
   with this request — never query RAG.
3. **Recon (one fast pass) + accounts first:** Manager dispatches `bb-scout`
   once — no iterative recon. From its board + `auth_portals`, Manager
   classifies auth-required vs unauthenticated leads. Before any auth lead
   dispatches, `bb-identity` provisions alias accounts (browser/Playwright +
   email-MCP OTP read-once; CAPTCHA → notify operator, unauth continues)
   and extracts cookies/JWTs to the per-role vault
   (`recon/<target>/sessions/<role>.env`, refs only downstream). Missing
   aliases → ask the operator, never invent identities.
4. **Plan + execute (extensive testing is the main goal):** `bb-appintel` if
   non-trivial → Team Lead writes 12-field task prompts (scope snapshot,
   budgets, kill criteria, vault env refs for auth leads, RAG slice
   UNVALIDATED; picker skills §5b). Lane A: `swarm.py` deterministic.
   Lane B: Manager spawns class `bb-spec-*` employees (generic fallback)
   in background where supported — all seats may use burp/browser/
   Playwright/email MCPs + curl as their task grants.
5. **Validate via Validator, decide at CSO:** Manager assigns each claim to
   `bb-validator` (pre-gate `verifier.py check --require-proof` → adversary
   → Blue/QA mandatory for authz/tenancy/money classes → Evidence Auditor →
   `validate_core` final gate). Validator returns one verdict; CSO then
   does the full-policy check and bounty recommendation before the writer
   drafts anything. Held-low → `bb-chainer`, re-gate. Refuted → kill w/ reason.
6. **Iterate:** new discoveries → new generated tasks; never repeat finished
   or disproven work. Loop until budget/`--max-leads`/no valuable tasks.
7. **Report:** `bb-writer` on verifier-PROVEN findings only. You read every
   report and submit nothing automatically.
8. **Receipt:** leads worked, claims, kills (with reasons), findings ready,
   coverage gap (any `hunt-*` never invoked = pipeline gap, not clean target),
   pending/blocked, state ref.

## modes

- `--bill` → `python3 bughunter/tools/context_bill.py --core bughunter/packs/core.txt`
- `--audit-skill <dir>` → follow `bb-write-skill` §6 checklist; report lint, bill, proof.

## hard rules

- No submit, ever — human does it.
- No PUT/PATCH/DELETE without explicit operator go-ahead (`--confirm-unsafe`).
- No passwords/cookies/OTPs/tokens in any state file, prompt, or log.
- Scope enforced outside the model; a prompt slip is dropped, not obeyed.
  The scope snapshot is immutable — newly discovered assets need their own
  `scope_checker.py` decision record before anyone touches them.
- RAG is injected upstream — slice it into tasks, never retrieve or fabricate it.
- Budget caps per worker and per run; a stuck loop is killed, not indulged.
- At most **2 specialized (`bb-spec-*`) agents at a time** — hard cap, operator may override per engagement (recorded in state).
- **The operator (user) is GOD:** execute the task as instructed; agents do not substitute their own sequencing/selection judgment for an explicit user instruction (hard invariants — authorization, no auto-submit, no secret leakage, no CAPTCHA bypass — still bind).
- Scope precedence (operator standing instruction): assets on the out-of-scope list are out (exclusion always wins); assets absent from the out-of-scope list are IN scope even if absent from the in-scope list (denylist mode, `--scope-mode denylist`); malformed assets stay out.
