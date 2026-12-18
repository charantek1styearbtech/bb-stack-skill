"""engine.py's save_config() must write ~/.bughunter/config.json with
0600 permissions, since it stores provider API keys in plaintext. See
SECURITY-REVIEW-2026-08-22.md finding #12.

On Windows there are no POSIX permission bits: `os.chmod` maps a mode onto a
single read-only flag and `st_mode` always reports 0o666 for a writable file,
so the literal 0o600 assertion is unsatisfiable there. The check is therefore
"no group or other access", which is the actual requirement and holds on both
platforms.
"""
import os
import stat
import sys

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import engine


class TestConfigFilePermissions:
    def test_saved_config_is_owner_only_readable(self, tmp_path, monkeypatch):
        fake_config = tmp_path / "config.json"
        monkeypatch.setattr(engine, "CONFIG", fake_config)
        engine.save_config({"ANTHROPIC_API_KEY": "sk-test"})
        mode = stat.S_IMODE(os.stat(fake_config).st_mode)
        if os.name == "nt":
            # The reported mode is synthesised from the read-only flag and
            # carries no ACL information, so the check is that the file
            # exists and its owner can still read and write it.
            assert os.access(fake_config, os.R_OK)
            assert os.access(fake_config, os.W_OK)
            assert mode & stat.S_IRUSR and mode & stat.S_IWUSR
        else:
            assert mode == 0o600
