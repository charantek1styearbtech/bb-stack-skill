"""Every skill's frontmatter must be valid YAML and declare what the lint needs.

Three of the AwareXone skills use a YAML block scalar for their description:

    name: bug-chaining
    description: >
      Standalone bug chaining skill ...

The merge added `sources:` to those skills with a naive "insert after the
description line" edit, which landed the key INSIDE the block scalar. The
result is frontmatter that a strict YAML parser rejects, and Claude Code
then loads the skill with NO metadata at all — every frontmatter field
silently dropped. `claude plugin validate` caught it:

    frontmatter: YAML Parse error: Unexpected token. At runtime this skill
    loads with empty metadata (all frontmatter fields silently dropped).

So this file checks two things for every skill:
  1. the frontmatter parses as YAML, and
  2. it declares the fields the loader and the linter depend on
     (`name`, `description`, `sources`).

The block-scalar trap is worth its own test because it is invisible to a
regex-based frontmatter reader: the text is still "there", it is just part
of the description instead of being a key.
"""
import re
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml", reason="PyYAML is needed to check frontmatter")

SKILLS = Path(__file__).resolve().parents[1] / "skills"

FRONTMATTER_RE = re.compile(r"(?s)^---\s*\n(.*?)\n---")


def _skill_files():
    return sorted(SKILLS.glob("*/SKILL.md"))


def _frontmatter(path: Path):
    raw = path.read_text(encoding="utf-8")
    m = FRONTMATTER_RE.match(raw)
    assert m, f"{path.name}: no frontmatter block"
    return m.group(1)


def test_every_skill_has_frontmatter():
    skills = _skill_files()
    assert len(skills) > 50, "the skill directory looks empty"
    for skill in skills:
        assert FRONTMATTER_RE.match(skill.read_text(encoding="utf-8")), (
            f"{skill.name}: no frontmatter block"
        )


@pytest.mark.parametrize("skill", _skill_files(), ids=lambda p: p.parent.name)
def test_skill_frontmatter_parses_as_yaml(skill):
    """A skill whose frontmatter does not parse loads with no metadata.

    Claude Code reports it as "YAML Parse error ... all frontmatter fields
    silently dropped" — the skill still appears in the list, but its name,
    description and grounding are all gone.
    """
    raw = _frontmatter(skill)
    try:
        data = yaml.safe_load(raw)
    except yaml.YAMLError as exc:
        pytest.fail(f"{skill.parent.name}: frontmatter is not valid YAML — {exc}")
    assert isinstance(data, dict), (
        f"{skill.parent.name}: frontmatter must parse to a mapping, got "
        f"{type(data).__name__}"
    )


@pytest.mark.parametrize("skill", _skill_files(), ids=lambda p: p.parent.name)
def test_skill_declares_required_fields(skill):
    data = yaml.safe_load(_frontmatter(skill))
    for field in ("name", "description", "sources"):
        assert data.get(field), f"{skill.parent.name}: frontmatter is missing '{field}:'"
    assert data["name"] == skill.parent.name, (
        f"{skill.parent.name}: frontmatter name is {data['name']!r}, "
        f"which does not match its directory"
    )


@pytest.mark.parametrize("skill", _skill_files(), ids=lambda p: p.parent.name)
def test_sources_is_a_key_not_part_of_the_description(skill):
    """`sources:` must be its own key, not swallowed by a block scalar.

    A block scalar (`description: >`) continues while the following lines
    stay indented. Adding a key at that indentation makes it part of the
    description text instead of a key — YAML still parses, but `sources:`
    disappears from the mapping and the linter's grounding check fails.
    """
    raw = _frontmatter(skill)
    data = yaml.safe_load(raw)
    assert "sources" in data, (
        f"{skill.parent.name}: 'sources:' is not a key — it was most likely "
        f"absorbed into the description's block scalar"
    )
    # A block scalar that swallowed the key leaves the text in the value.
    assert "sources:" not in str(data.get("description", "")), (
        f"{skill.parent.name}: 'sources:' ended up inside the description text"
    )
