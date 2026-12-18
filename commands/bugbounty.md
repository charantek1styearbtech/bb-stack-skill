---
name: bugbounty
description: "Alias for /bb-stack — the Autonomous Bug Bounty Command Center. Identical behavior: one entry point that resolves scope, runs the CSO loop with dynamically delegated departments, gates claims through adversary/Blue/QA + verifier, and stops before submit. Usage mirrors /bb-stack: /bugbounty target.com [--aliases a@own,b@own] [--workers N] [--skills …] [--max-leads M]."
---

# /bugbounty

Alias entry point. Invoke the **`bb-stack` skill** exactly as `/bb-stack`
does — same parse flags, ground rules, stages 1–8, gates, and receipt.
All logic lives in `skills/bb-stack/SKILL.md`; do not fork behavior here.

Quick form:

```
/bugbounty target.com --aliases a@own,b@own
```
