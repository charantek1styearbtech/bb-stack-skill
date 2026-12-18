"""Regression tests for the standalone install/uninstall path under bash 3.2.

bash 3.2 — still the default /bin/bash on macOS — aborts under `set -u` when an
empty array is expanded as "${arr[@]}". install.sh and uninstall.sh both build a
command-prefix array that stays empty whenever the target bin directory is
writable (the common case), so `--agent standalone` failed before it installed
anything:

    ./install.sh: line 283: install_cmd[@]: unbound variable

These tests drive the real scripts end to end in a temp bin directory, so the
regression cannot come back unnoticed on a bash 4+ developer machine.
"""

import os
import shutil
import subprocess

import pytest

from tests.bash_helper import bash_path

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASH = bash_path()  # a bash that can run Windows-path scripts (not the WSL stub)

pytestmark = pytest.mark.skipif(BASH is None, reason="bash not available")


def _run(script, args, bin_dir):
    env = {
        **os.environ,
        "BBHUNTER_BIN_DIR": str(bin_dir),
        "BBHUNTER_SKIP_DEPS": "1",
    }
    return subprocess.run(
        [BASH, os.path.join(REPO, script), *args],
        cwd=REPO, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120,
    )


def _installed_command_is_the_engine(bin_dir):
    """True when <bin>/bughunter resolves to bughunter/engine.py.

    On POSIX this is a symlink, so realpath() follows it. On Windows, `ln -s`
    in Git Bash COPIES the file unless MSYS=winsymlinks:nativestrict is set —
    and that mode needs Administrator, because creating a Windows symlink is
    a privileged operation. So the Windows install is a regular file with the
    same contents, and the check has to accept that too.
    """
    installed = bin_dir / "bughunter"
    engine = os.path.join(REPO, "bughunter", "engine.py")
    if installed.is_symlink():
        return os.path.realpath(installed) == os.path.realpath(engine)
    try:
        with open(installed, "rb") as fh:
            got = fh.read()
        with open(engine, "rb") as fh:
            want = fh.read()
    except OSError:
        return False
    return got == want


def test_standalone_install_succeeds(tmp_path):
    bin_dir = tmp_path / "bin"
    proc = _run("install.sh", ["--agent", "standalone"], bin_dir)

    assert "unbound variable" not in proc.stderr, proc.stderr
    assert proc.returncode == 0, proc.stderr
    assert (bin_dir / "bughunter").exists()
    assert _installed_command_is_the_engine(bin_dir)


def test_standalone_install_links_to_engine(tmp_path):
    bin_dir = tmp_path / "bin"
    _run("install.sh", ["--agent", "standalone"], bin_dir)
    assert _installed_command_is_the_engine(bin_dir)


def test_standalone_install_is_idempotent(tmp_path):
    bin_dir = tmp_path / "bin"
    _run("install.sh", ["--agent", "standalone"], bin_dir)
    proc = _run("install.sh", ["--agent", "standalone"], bin_dir)
    assert proc.returncode == 0, proc.stderr
    assert (bin_dir / "bughunter").exists()
    assert _installed_command_is_the_engine(bin_dir)


def test_standalone_uninstall_removes_the_command(tmp_path):
    bin_dir = tmp_path / "bin"
    _run("install.sh", ["--agent", "standalone"], bin_dir)
    assert (bin_dir / "bughunter").exists()

    proc = _run("uninstall.sh", ["--agent", "standalone", "--yes"], bin_dir)
    assert "unbound variable" not in proc.stderr, proc.stderr
    assert proc.returncode == 0, proc.stderr
    assert not (bin_dir / "bughunter").exists()


@pytest.mark.parametrize("script", ["install.sh", "uninstall.sh", "install_tools.sh"])
def test_scripts_parse_under_bash(script):
    proc = subprocess.run([BASH, "-n", os.path.join(REPO, script)],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert proc.returncode == 0, proc.stderr


def test_empty_array_expansion_idiom_survives_nounset():
    """The idiom itself, pinned — this is what bash 3.2 rejects without the fix."""
    broken = subprocess.run(
        [BASH, "-c", 'set -euo pipefail; a=(); "${a[@]}" true'],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    fixed = subprocess.run(
        [BASH, "-c", 'set -euo pipefail; a=(); ${a[@]+"${a[@]}"} true'],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    # On bash 4+ both succeed; on bash 3.2 only the guarded form does.
    assert fixed.returncode == 0, fixed.stderr
    if broken.returncode != 0:
        assert "unbound variable" in broken.stderr


def test_guarded_expansion_still_passes_a_non_empty_prefix():
    proc = subprocess.run(
        [BASH, "-c", 'set -euo pipefail; a=(echo); ${a[@]+"${a[@]}"} marker'],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == "marker"
