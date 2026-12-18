"""Agent frontmatter contract.

History matters here, because the current rule looks odd without it:

  * Agents originally carried a `tools:` YAML mapping (`bash: true`, `write: false`).
  * That allowlist did not bind. On Claude Code 2.1.347 behind a local proxy every
    plugin agent spawned with NO tools: it emitted one line of prose and exited
    with tool_uses=0. Providers lacking Anthropic's tool format leaked their native
    syntax instead (`<]minimax[>…`, `｜DSML｜ calls`), which the harness read as no
    tool call at all. Built-in agents that omit `tools:` (general-purpose,
    Explore) worked every time.
  * `model:` pins named Anthropic ids the proxy did not list
    (claude-opus-5-5, claude-haiku-4-5-20251001). Removed so agents inherit the
    session model.

So the contract is now:
  - frontmatter opens the file and carries `name` + `description`
  - NO `tools:` field (full access inherited)
  - NO `model:` field (inherit the session model)

`credential-hunter` used to assert a `question: true` tool; the equivalent today
is the AskUserQuestion tool it inherits like every other tool.
"""
from pathlib import Path

import pytest
import yaml


REPO_ROOT = Path(__file__).resolve().parents[1]
AGENTS_DIR = REPO_ROOT / "bughunter" / "agents"


def _frontmatter(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---\n"), f"{path.name}: file must open with frontmatter"
    block = text.split("---", 2)[1]
    data = yaml.safe_load(block)
    assert isinstance(data, dict), f"{path.name}: frontmatter must be a YAML mapping"
    return data


def _agent_files() -> list[Path]:
    return [p for p in sorted(AGENTS_DIR.glob("*.md"))
            if p.read_text(encoding="utf-8").startswith("---\n")]


def test_agents_have_no_tools_allowlist():
    """Full tool access is inherited, not enumerated.

    An enumerated allowlist is the fragile form: one unknown or misspelled name
    can void it, and the agent then gets no tools at all.
    """
    files = _agent_files()
    assert files, "no agent files found"
    for path in files:
        data = _frontmatter(path)
        assert "tools" not in data, (
            f"{path.name}: `tools:` must be omitted so the agent inherits full access")


def test_agents_have_no_model_pin():
    """Agents inherit the session model; the proxy does not list the old ids."""
    for path in _agent_files():
        data = _frontmatter(path)
        assert "model" not in data, (
            f"{path.name}: `model:` pin routes the agent to an id the proxy may not list")


def test_agents_have_name_and_description():
    for path in _agent_files():
        data = _frontmatter(path)
        assert data.get("name"), f"{path.name}: missing name"
        assert data.get("description"), f"{path.name}: missing description"


def test_frontmatter_is_valid_yaml():
    """A raw ': ' inside an unquoted description breaks the whole document and
    silently drops every field — the original bb-adversary failure."""
    for path in _agent_files():
        _frontmatter(path)  # raises on invalid YAML


def test_credential_hunter_asks_before_spray():
    """credential-hunter must stop for a human go/no-go before the live spray
    stage. It has no tool allowlist any more, so the contract is in the body."""
    text = (AGENTS_DIR / "credential-hunter.md").read_text(encoding="utf-8").lower()
    assert "go/no-go" in text or "go / no-go" in text, "must require human go/no-go"
    assert "spray" in text, "must reference the spray stage it gates"
