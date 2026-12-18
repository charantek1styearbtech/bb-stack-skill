---
name: bbstack-agents
description: "Show the bb-stack cast roster — departments, agent files, model tiers (Haiku volume / Opus judgment), tool permissions, and gate order. Read-only informational command: runs no hunt, spawns no agent, touches no target. Usage: /bbstack-agents. To actually hunt, use /bb-stack (alias /bugbounty, /bbstack)."
---

# /bbstack-agents

Informational roster only. Do NOT run a hunt, spawn agents, or touch targets.

## Do this

1. Read `skills/bb-stack/references/departments.md` (routing table,
   capability-isolation matrix, gate order).
2. Read the `model:` + `tools:` frontmatter of each `bughunter/agents/bb-*.md`.
3. Print a compact table: department → agent file → model tier → may/may-not.
4. Note the gate order (verifier pre-gate → adversary → Blue → QA →
   Evidence Auditor → validate_core → CSO → writer) and that `/bb-stack`
   is the only hunting entry point.
