"""Locate a bash that can actually run this repo's shell scripts.

On Windows, `bash` on PATH is often the WSL launcher stub
(`C:\\Windows\\System32\\bash.exe`). That stub rewrites a Windows path
argument by DROPPING the backslashes:

    C:\\Users\\me\\repo\\script.sh   ->   CUsersmereposcript.sh

so every shell script in this repo fails with "No such file or directory" —
which looks like a broken script rather than a broken interpreter.

Git Bash (shipped with Git for Windows) handles those paths correctly. This
module finds a bash that works:

  1. an explicit override (`BUGHUNTER_BASH` / `BASH` env var),
  2. Git Bash, if installed (checked before the WSL stub),
  3. any other `bash` on PATH that is NOT the WSL stub,
  4. plain `bash`, as a last resort.

`bash_path()` returns the executable; `run_bash()` is a `subprocess.run`
wrapper that uses it.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

# Git Bash locations, most-preferred first.
_GIT_BASH_CANDIDATES = (
    r"C:\Program Files\Git\bin\bash.exe",
    r"C:\Program Files\Git\usr\bin\bash.exe",
    r"C:\Program Files (x86)\Git\bin\bash.exe",
    r"C:\Program Files (x86)\Git\usr\bin\bash.exe",
)

# The WSL launcher stub: it mangles Windows path arguments.
_WSL_STUB = os.path.normcase(
    os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "bash.exe")
)


def _is_wsl_stub(path: str | None) -> bool:
    if not path:
        return False
    try:
        return os.path.normcase(os.path.abspath(path)) == _WSL_STUB
    except OSError:
        return False


def bash_path() -> str:
    """The best available bash executable for running this repo's scripts."""
    for var in ("BUGHUNTER_BASH", "BASH"):
        override = os.environ.get(var)
        if override and os.path.isfile(override):
            return override

    for candidate in _GIT_BASH_CANDIDATES:
        if os.path.isfile(candidate):
            return candidate

    found = shutil.which("bash")
    if found and not _is_wsl_stub(found):
        return found

    # Last resort: the WSL stub. Scripts that take a Windows path will still
    # fail, but a caller that only pipes script text through stdin works.
    return found or "bash"


def run_bash(args: list[str], **kwargs) -> subprocess.CompletedProcess:
    """Run `bash <args...>` with the best available bash."""
    return subprocess.run([bash_path(), *args], **kwargs)
