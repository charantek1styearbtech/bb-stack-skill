"""ElementalSouls engagement engine — the deterministic orchestrator.

This package holds the engine's implementation modules (scope, state, recon,
osint, skill_map, closure, agent, verifier, memory, attack_metrics, diff and
the orchestrator itself).

Why a sub-package
-----------------
The unified repo also contains the AwareXone execution layer under
`bughunter/`, which contributes top-level modules named `agent`, `engine`,
`memory` and `verifier`. When both trees are on `sys.path` (which is exactly
what the test suite does), those four names collide and which file wins
depends on `sys.path` order — so `import engine` could silently resolve to
`bughunter/engine.py` (the standalone AI CLI) instead of this orchestrator.

Moving the engine modules under `engine/eng/` gives them the qualified name
`eng.*` and removes the collision entirely, while the sibling modules still
import each other with plain relative imports (`from .scope import Scope`).

The engine remains runnable as a script from the repo root:

    python engine/eng/engine.py --scope engine/engagement.example.json

and via the package path:

    python -m eng.engine --scope engine/engagement.example.json
"""
