---
name: bb-write-skill
description: Author or audit a bug-bounty skill the disciplined way. Produces a lint-clean skills/<name>/SKILL.md with enforced frontmatter, a cheap context bill, an explicit output contract, and — the part most people skip — a plan to prove the skill helps via an ablation eval, with a rule to delete it if it does not. Use when adding a new hunt-* skill, when a skill is vague or bloated, or when you want to know whether a skill actually earns its context cost.
sources: public_research, operator_experience
---

# bb-write-skill — how to build a skill that earns its place

gstack's defining discipline is not the number of skills; it is that **every skill
is measured against the same model without it, and skills that lose get deleted.**
This skill applies that discipline to this repo.

Three gates, in order: **format → cost → proof.** A skill that fails any one does
not ship.

---

## 1. FORMAT — enforced by the linter

Every `skills/<name>/SKILL.md` must pass `scripts/lint_skills.py`. The hard rules:

| Rule | Value |
|---|---|
| Frontmatter | between the first two `---` lines |
| `name` | `^[a-z0-9-]+$` and **equals the directory name** |
| `description` | present, ≤1024 chars, states **when to use it** (it is the routing signal) |
| `sources:` | **required** — `community`, `public_research`, `disclosed_reports`, `operator_experience` |
| `report_count:` | required for `hunt-*` skills (integer; `0` is fine if `sources:` justifies) |
| body | ≤500 lines (move bulk to `references/`) |
| control chars | none (they make the file binary to ripgrep) |

```bash
python3 scripts/lint_skills.py skills/<name>
```

### The description is a router, not a blurb

The model selects skills by description. Write it as **trigger → capability**:
`"Use when <situation the user is in>. Does <specific thing>."` A description that
reads like marketing ("comprehensive guide to...") routes badly and wastes tokens.

Bad: `"Everything about XSS."`
Good: `"Use when a reflected or stored input reaches an HTML context and you need to
confirm executable execution and impact."`

---

## 2. COST — the context bill

Every skill you add taxes every session. Measure before you merge:

```bash
python3 bughunter/tools/context_bill.py --core bughunter/packs/core.txt
```

- Keep `description` tight. It is the whole passive cost.
- Do **not** put the skill in `bughunter/packs/core.txt` unless you would be annoyed
  if it did not load. Opt-in is the default.
- If the total exceeds your budget, `context_bill.py --assert-max N` fails CI.
- Bulk reference material goes in `skills/<name>/references/`, loaded on demand.

Target: core set under ~2500 estimated tokens. (Measured today: full library
19,310; core 12 skills 1,823 = 9%.)

---

## 3. PROOF — the ablation, and the delete rule

A skill is a hypothesis: *this document makes an agent better at X.* Test it.

```bash
# the repo's ablation harness: same agent, skills-on vs skills-off
python3 eval/run_eval.py            # v0: Juice Shop (weak, memorized)
python3 eval/run_eval_ps_auto.py    # v1: PortSwigger labs (stronger)
```

Protocol:

1. Pick a target the skill's class applies to, with a **self-grading oracle**.
2. Run N times **with** the skill and N times **without** (`--disable-slash-commands`),
   model held constant, target reset between runs.
3. Record solve rate, turns, cost. Compute the delta and its variance.
4. **Report the confidence range.** A 22-point gain with a range crossing zero is
   not a gain. gstack publishes its own null result and deleted `/investigate`
   and `/cso` when they showed no effect — do the same.

**The delete rule:** if a skill does not beat the same model without it, beyond
noise, delete it. A library of unproven skills is a library of permanent context tax.

Non-hunt skills (orchestration, writing, evidence) may not fit a solve-rate oracle.
Then prove them by outcome: did the report pass triage? did the gate cut false
positives? — measured, not asserted.

---

## 4. STRUCTURE of a good skill

Follow the pattern the strong skills in this repo already use:

```
## 0. ROUTING        — which tool/skill for which signal (a table)
## 1..N              — the actual procedure, commands, payloads
## OUTPUT CONTRACT   — exactly what the agent returns (JSON shape)
## ANTI-PATTERNS     — what this is not / common failures
## PROVENANCE        — sources, and the eval that justified it
```

The **output contract** is what makes a skill composable: a downstream agent or
gate can consume it without reading prose. If your skill produces findings, return
the contract from `bb-agent-stack` §3 (with `accounts`, `evidence.control`,
`evidence.reproduce`).

---

## 5. NAMING and placement

- `hunt-<class>` — one vulnerability class, hunt-oriented (needs `report_count:`).
- `bb-<topic>` — cross-cutting capability (orchestration, evidence, authoring).
- `<topic>` — a tool wrapper or reference.
- Command wrappers live in `commands/<name>.md` and point at the skill.

Register a new *agent* (not skill) in `.claude-plugin/plugin.json` under `agents:`.

---

## 6. CHECKLIST before you call it done

- [ ] `python3 scripts/lint_skills.py skills/<name>` → 0 errors
- [ ] description states the trigger, not a summary
- [ ] `sources:` set; `report_count:` set for hunt-*
- [ ] body ≤500 lines; bulk moved to `references/`
- [ ] output contract defined and JSON-shaped
- [ ] context bill measured; not added to core unless it earns it
- [ ] ablation run, delta + confidence recorded, or an explicit reason it cannot be
      ablation-tested
- [ ] if it lost the ablation: **deleted**
