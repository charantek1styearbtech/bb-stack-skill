"""Canonical data-path resolver for the unified bug-bounty toolkit.

ONE source of truth for where recon, findings, reports and memory live.
Both the AwareXone execution layer (bughunter/) and the ElementalSouls
knowledge layer (engine/, cbh/) resolve through here.

Resolution order:
  1. $BUGHUNTER_HOME          explicit override (absolute or ~-prefixed)
  2. the unified repo root    when this checkout is writable (the common case)
  3. ~/.bughunter             read-only install fallback

The repo root is the parent of the `bughunter/` package.

Import robustness
-----------------
This module is reached in three different ways, and all three must work:

  1. as `bughunter.paths`      — the package is imported normally
  2. as `paths`                — the caller put `bughunter/` on sys.path
                                (pytest.ini's `pythonpath = bughunter`)
  3. as a script               — the caller is `bughunter/tools/lead_board.py`,
                                whose sys.path[0] is `bughunter/tools/`, so
                                NEITHER `bughunter.paths` nor `paths` resolves

Case 3 is why every tool uses `_shared_home()` below rather than importing
`paths` directly: it locates this module by FILE PATH, so it works no matter
how the caller was launched.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
REPO_ROOT = PACKAGE_DIR.parent


def data_home() -> Path:
    """The one writable root that holds recon/, findings/, reports/, memory/."""
    env = os.environ.get("BUGHUNTER_HOME")
    if env:
        return Path(os.path.expanduser(env)).resolve()
    try:
        if os.access(REPO_ROOT, os.W_OK):
            return REPO_ROOT
    except OSError:
        pass
    return Path.home() / ".bughunter"


def sub(*parts: str) -> Path:
    """A path under the shared data root."""
    return data_home().joinpath(*parts)


DATA_HOME = data_home()
RECON = sub("recon")
FINDINGS = sub("findings")
REPORTS = sub("reports")
MEMORY = sub("memory")
LEADS = MEMORY / "leads"
HUNT_MEMORY = sub("hunt-memory")
TARGETS = sub("targets")
WORDLISTS = PACKAGE_DIR / "wordlists"


def shared_home() -> str:
    """The shared data root as a string, resolved from ANY import context.

    Tools that run as scripts (`python bughunter/tools/lead_board.py`) cannot
    `import paths`, because their sys.path[0] is their own directory. They
    call this instead: it loads this module by file path, so it works
    regardless of how the process was launched.

    Returns the shared data root as a string path.
    """
    # Fast path: the module is already imported under either name.
    mod = sys.modules.get("paths")
    if mod is None:
        mod = sys.modules.get("bughunter.paths")
    if mod is not None and getattr(mod, "data_home", None) is not None:
        return str(mod.data_home())

    # Slow path: load this file directly by path.
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "_bughunter_paths", str(PACKAGE_DIR / "paths.py")
    )
    if spec is None or spec.loader is None:
        return str(REPO_ROOT)
    loaded = importlib.util.module_from_spec(spec)
    sys.modules["_bughunter_paths"] = loaded
    try:
        spec.loader.exec_module(loaded)
    except Exception:
        sys.modules.pop("_bughunter_paths", None)
        return str(REPO_ROOT)
    return str(loaded.data_home())
