"""Pytest bootstrap for the ElementalSouls engine test suite.

The engine implementation lives in `engine/eng/` (a package) so its module
names — `agent`, `engine`, `memory`, `verifier` — cannot collide with the
AwareXone layer's modules of the same name under `bughunter/`.

The tests import that package as `eng`, so this directory's parent (which
holds the `eng/` package) must be on `sys.path`.
"""

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_ENGINE_PARENT = os.path.dirname(_HERE)  # the dir that contains `eng/`

if _ENGINE_PARENT not in sys.path:
    sys.path.insert(0, _ENGINE_PARENT)
