"""Skill content tells an agent what to install and run. A `pip install <name>`
of a quarantined or wrong-owner PyPI name is a supply-chain trap: if the
quarantine is lifted, the agent installs a stranger's code on a hunter's machine,
which holds bug-bounty tokens and session cookies. This guard fails if a known-bad
install name reappears in skills/. Reported in GHSA-7r2g-4cwq-g66g (@sga95)."""
import os
import re
import unittest

_SKILLS = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "skills"
)

# PyPI names that must never appear in a `pip install` in skill content.
# graphql-cop: author never published it; the name is quarantined (PEP 792).
# trufflehog3: a different project from TruffleSecurity's `trufflehog` that the
# skills actually invoke.
_BANNED_PIP = ("graphql-cop", "trufflehog3")


def _skill_files():
    for root, _dirs, files in os.walk(_SKILLS):
        for f in files:
            if f.endswith((".md", ".sh", ".py")):
                yield os.path.join(root, f)


# Phrases that turn a `pip install <banned>` mention into a warning about the
# banned name rather than an instruction to run it. A skill that says "NOT
# `pip install graphql-cop` — that name is UNCLAIMED on PyPI ... install from
# source" is the guard working correctly; the agent is told to clone the repo
# instead.
_NEGATION_MARKERS = (
    "not `pip install",
    "not pip install",
    "do not `pip install",
    "do not pip install",
    "don't `pip install",
    "don't pip install",
    "never `pip install",
    "never pip install",
    "instead of `pip install",
    "instead of pip install",
    "rather than `pip install",
    "rather than pip install",
    "avoid `pip install",
    "avoid pip install",
)


def _is_warning_context(line: str) -> bool:
    """True when the line WARNS about the banned install rather than prescribing it."""
    lowered = line.lower()
    return any(marker in lowered for marker in _NEGATION_MARKERS)


class SkillInstallSafetyTests(unittest.TestCase):
    def test_no_banned_pip_installs(self):
        hits = []
        for path in _skill_files():
            with open(path, encoding="utf-8", errors="replace") as fh:
                text = fh.read()
            for name in _BANNED_PIP:
                # the banned name as a DIRECT install target (after optional flags),
                # not a path like `graphql-cop/requirements.txt` from a source clone
                # and not the value of `-r`.
                pat = r"\bpip(?:3)?\s+install\b(?:\s+-{1,2}[^\s]+)*\s+" + re.escape(name) + r"(?![\w./-])"
                for match in re.finditer(pat, text):
                    # A skill may legitimately WARN against the quarantined name
                    # ("NOT `pip install graphql-cop` — that name is UNCLAIMED on
                    # PyPI ... install from source"). That is the guard working,
                    # not a violation: the text tells the agent not to run it.
                    # Only an install the skill actually prescribes is a hit.
                    line = text[text.rfind("\n", 0, match.start()) + 1:
                                text.find("\n", match.end()) if text.find("\n", match.end()) != -1
                                else len(text)]
                    if _is_warning_context(line):
                        continue
                    hits.append(f"{os.path.relpath(path, _SKILLS)} -> pip install {name}")
        self.assertEqual(hits, [], "banned pip install name(s) in skill content:\n" + "\n".join(hits))


if __name__ == "__main__":
    unittest.main()
