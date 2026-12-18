"""Path-independent sibling imports for the `memory` package.

The `memory` package under `bughunter/` is imported two ways in this repo:

  * as a package      -> `from memory.schemas import ...` (needs `bughunter/`
                         on sys.path; pytest.ini's `pythonpath = bughunter`
                         provides it)
  * as a script dir   -> `python bughunter/memory/audit_log.py`, where
                         sys.path[0] is `bughunter/memory/` itself and there is
                         NO `memory` package name to import from.

It can also be shadowed: the repo root has a `memory/` DATA directory (the
shared lead-board ledger). Python treats that directory as a PEP 420
namespace package, so `import memory` can resolve to the data dir instead of
this code package, depending on sys.path order.

To be robust in every context, each module in this package imports its
siblings through the helpers below, which resolve the sibling by FILE PATH
rather than by import name. That sidesteps the namespace-package shadowing
entirely and works identically as a package and as a script.

`from memory._bootstrap import sibling` returns the imported module object.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

_PKG_DIR = Path(__file__).resolve().parent


def sibling(name: str) -> ModuleType:
    """Import the sibling module `name` from this package, by file path.

    Raises ImportError if there is no such sibling.

    IMPORTANT: the module object is cached under BOTH its private name and its
    canonical package name (`memory.<name>`), and an already-imported module
    is reused rather than re-executed. Without that, `memory.schemas` would
    be loaded twice — once as `memory.schemas` and once as
    `_bughunter_memory_schemas` — and the two copies would define DIFFERENT
    classes. A caller catching `memory.schemas.SchemaError` would then not
    catch the one raised by `memory.audit_log`.
    """
    path = _PKG_DIR / f"{name}.py"
    if not path.is_file():
        raise ImportError(f"no sibling module {name!r} in {_PKG_DIR}")

    # 1. Reuse the canonical module if it is already imported. This keeps
    #    exception classes identical across the package.
    canonical = sys.modules.get(f"memory.{name}")
    if canonical is not None and getattr(canonical, "__file__", None):
        try:
            if Path(canonical.__file__).resolve() == path.resolve():
                return canonical
        except OSError:
            pass

    # 2. Reuse our private cached copy.
    cache_key = f"_bughunter_memory_{name}"
    cached = sys.modules.get(cache_key)
    if cached is not None:
        return cached

    spec = importlib.util.spec_from_file_location(cache_key, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load sibling module {name!r} from {path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[cache_key] = mod
    # Also register under the canonical package name, so a later
    # `import memory.schemas` reuses THIS copy instead of executing the file
    # again and creating a second, distinct set of classes.
    sys.modules.setdefault(f"memory.{name}", mod)
    try:
        spec.loader.exec_module(mod)
    except BaseException:
        sys.modules.pop(cache_key, None)
        sys.modules.pop(f"memory.{name}", None)
        raise
    return mod


# Make `from _bootstrap import sibling` work in BOTH import contexts:
#   * as a script  -> this file's own dir is on sys.path (sys.path[0])
#   * as a package -> `bughunter/memory/` is NOT on sys.path, so the flat
#                     name `_bootstrap` would not resolve.
# Putting this directory on sys.path makes the flat name resolve in both.
_PKG_STR = str(_PKG_DIR)
if _PKG_STR not in sys.path:
    sys.path.insert(0, _PKG_STR)


def fcntl():
    """The portable file-lock shim (real fcntl on POSIX, msvcrt on Windows)."""
    return sibling("_filelock").fcntl
