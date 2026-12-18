---
name: roast
description: "Roast & Rebuild local audit — 6-module evidence-cited repo audit (Roast, Security, Architecture, Customer Flow, Growth, Founder Briefing), scored 1-10 with file:line citations. Deterministic verifiers: semgrep + gitleaks + dep-audit via the bundled runner. Local-only by default; --url is the network opt-in. Usage: /roast [--url https://...] [--delta] [--triage sig=status] [--export-json] [--security-only] [--no-verifiers]. Skill: skills/roast (OpenCode project mirror: .opencode/skills/roast)."
---

# /roast

Invoke the **`roast` skill** (Roast & Rebuild, v0.7.1) and run its SKILL.md
workflow exactly: Phase 0 stack detection → Phase 0.5 project-shape →
Phase 1 deterministic verifiers (bundled runner
`<skill-dir>/runner/dist/cli.cjs`, needs Node 18+) → Phase 2 modules →
Phase 3 top-3 → Phase 4 output. Read-only audit: no fixes, no edits.
Every finding must cite a verified `path:line`; never invent citations,
never read/log `.env` values, no network without explicit `--url`.

Arguments (pass through verbatim): $ARGUMENTS
