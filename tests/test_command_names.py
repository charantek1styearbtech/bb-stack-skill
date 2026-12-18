"""A command's frontmatter `name:` must match its filename.

Claude Code registers a command under its frontmatter `name:` when one is
present, and that name is a GLOBAL slot. During the merge, ElementalSouls'
commands were renamed `diff.md` -> `es-diff.md` so they would not collide with
AwareXone's commands of the same name — but the `name:` field was left
behind, so `es-diff.md` still claimed the bare `/diff` and refused
Claude Code's built-in diff panel:

    cc-plugin-diff: could not register /diff: "/diff" refused: it is the
    plugin's /bug-bounty-hunter:es-diff; the diff panel is unavailable

The same squatting would shadow `/recon`, `/hunt`, `/scope`, `/report`,
`/triage` and `/validate`.

Two rules, both checked here:
  1. a command's declared name equals its filename stem, and
  2. no two commands declare the same name.
"""
import re
from pathlib import Path

import pytest

COMMANDS = Path(__file__).resolve().parents[1] / "commands"

NAME_RE = re.compile(r"(?m)^name:\s*(\S+)\s*$")


def _command_files():
    return sorted(p for p in COMMANDS.glob("*.md") if p.name != "README.md")


def _declared_name(path: Path) -> str:
    """The name Claude Code will register this command under."""
    m = NAME_RE.search(path.read_text(encoding="utf-8"))
    # No `name:` -> Claude Code derives it from the filename.
    return m.group(1) if m else path.stem


def test_every_command_name_matches_its_filename():
    mismatched = [
        f"{p.name} declares '{_declared_name(p)}'"
        for p in _command_files()
        if _declared_name(p) != p.stem
    ]
    assert not mismatched, (
        "command name must match the filename (a mismatch squats on a global "
        "command slot):\n  " + "\n  ".join(mismatched)
    )


def test_no_two_commands_declare_the_same_name():
    seen: dict[str, list[str]] = {}
    for p in _command_files():
        seen.setdefault(_declared_name(p), []).append(p.name)
    dupes = {name: files for name, files in seen.items() if len(files) > 1}
    assert not dupes, (
        "these command names are claimed by more than one file:\n  "
        + "\n  ".join(f"{n}: {files}" for n, files in dupes.items())
    )


@pytest.mark.parametrize(
    "builtin",
    ["diff", "init", "config", "help", "login", "logout", "status", "review"],
)
def test_no_command_squats_a_claude_code_builtin(builtin):
    """A plugin command must not claim a built-in's bare name.

    Claude Code refuses to register a built-in when a plugin already owns the
    slot, and reports it as the built-in being unavailable for the session.
    """
    owners = [p.name for p in _command_files() if _declared_name(p) == builtin]
    assert not owners, (
        f"'{builtin}' is a Claude Code built-in, but it is claimed by "
        f"{owners} — rename the command or drop its `name:` field so it "
        f"follows its filename"
    )
