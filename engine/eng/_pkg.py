"""Make `engine/eng/*.py` work BOTH as a package and as a plain script.

The engine modules use relative imports (`from .scope import Scope`) so they
can live in a package without colliding with the AwareXone layer's top-level
`agent` / `engine` / `memory` / `verifier` modules. But upstream ran them as
loose scripts:

    python engine/eng/engine.py --scope engine/engagement.example.json

A relative import only works when the module is imported *as part of a
package*. When Python runs a file directly, `__package__` is empty and
`from .scope import ...` raises `ImportError: attempted relative import with
no known parent package`.

The fix is small. The `IMPORT_NAME` opcode resolves a relative import
against the *importing module's* `__package__` global, so a module-level
assignment is enough — no re-execution of the module is needed:

    import sys, os
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    __package__ = "eng"
    from .scope import Scope          # -> eng.scope

Both the `__package__` assignment and the `sys.path` insert must happen at
module level, before the first relative import. `ensure_package()` below
returns the package name for callers that want it, but the assignment itself
has to be written into the calling module's globals — so each engine module
does this inline:

    from ._pkg import PKG_NAME
    __package__ = PKG_NAME
"""

from __future__ import annotations

import sys
from pathlib import Path

PKG_NAME = "eng"
_PKG_DIR = Path(__file__).resolve().parent
_PARENT_DIR = _PKG_DIR.parent

# Put the package's parent directory on sys.path at IMPORT time, so that the
# very first relative import (`from ._pkg import ...`) resolves even when this
# module is loaded as a plain script.
_PARENT_STR = str(_PARENT_DIR)
if _PARENT_STR not in sys.path:
    sys.path.insert(0, _PARENT_STR)


def prepare() -> str:
    """Ensure the package is importable. Returns the package name.

    Callers must also assign `__package__ = PKG_NAME` at module level for the
    relative imports to resolve. This helper only handles the sys.path half,
    which can be done from anywhere.
    """
    parent = str(_PARENT_DIR)
    if parent not in sys.path:
        sys.path.insert(0, parent)
    return PKG_NAME
