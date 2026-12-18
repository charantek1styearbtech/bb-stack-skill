---
name: bbstack
description: "Alias for /bb-stack (no-hyphen spelling) — the Autonomous Bug Bounty Command Center. Identical behavior: invoke the bb-stack skill. Canonical entry remains /bb-stack; this alias exists only so the no-hyphen spelling works. Usage mirrors /bb-stack: /bbstack target.com [--aliases a@own,b@own] [--workers N] [--skills …] [--max-leads M]."
---

# /bbstack

Alias entry point. Invoke the **`bb-stack` skill** exactly as `/bb-stack`
does — same parse flags, ground rules, stages 1–8, gates, and receipt.
All logic lives in `skills/bb-stack/SKILL.md`; do not fork behavior here.
