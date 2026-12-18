"""skill_picker.py — deterministic inbuilt-skill selection for bb-stack tasks.

Post-removal contract (2026-12-16): bug-bounty-only skills were removed from
this folder's Claude config (skills/), so the picker's maps still name them
but `pick()` must only ever RETURN skills that exist on disk. Removed
primaries degrade gracefully (filtered, never fabricated).
"""

import skill_picker as sp


def _names(picks):
    return [p["skill"] for p in picks]


def test_picker_only_returns_existing_skills():
    combos = [
        dict(vuln_class="idor", endpoint="/api/v2/invoices/{id}"),
        dict(vuln_class="graphql", endpoint="/graphql"),
        dict(vuln_class="sqli", endpoint="/search", phase="validate"),
        dict(endpoint="https://bucket.s3.amazonaws.com/f", signal="upload"),
        dict(endpoint="https://api.example.com/graphql", phase="recon"),
        dict(vuln_class="web3", endpoint="/swap"),
    ]
    for kw in combos:
        for p in sp.pick(**kw):
            assert sp.skill_exists(p["skill"]), f"returned missing skill {p['skill']}"
            assert p["path"] == f"skills/{p['skill']}/SKILL.md"


def test_removed_primary_degrades_gracefully():
    names = _names(sp.pick(vuln_class="idor", endpoint="/api/v2/invoices/{id}"))
    assert "hunt-idor" not in names  # removed from skills/ — filtered, not faked


def test_lead_skill_pins_existing_primary():
    picks = sp.pick(skill_hint="graphql-audit", endpoint="/graphql")
    assert picks and picks[0]["skill"] == "graphql-audit"
    assert picks[0]["primary"] is True


def test_keyword_rules_kept_skills():
    names = _names(sp.pick(endpoint="/graphql", tech=["GraphQL"]))
    assert "graphql-audit" in names
    names = _names(sp.pick(endpoint="https://bucket.s3.amazonaws.com/f",
                           signal="pre-signed upload url"))
    assert "cloud-pentest" in names


def test_limit_and_dedup():
    picks = sp.pick(endpoint="/graphql", limit=2)
    assert len(picks) <= 2
    assert len(_names(picks)) == len(set(_names(picks)))
    picks = sp.pick(endpoint="/graphql", limit=10)
    assert _names(picks).count("graphql-audit") == 1


def test_es_command_only_when_file_exists():
    picks = sp.pick(vuln_class="web3")
    by_name = {p["skill"]: p for p in picks}
    assert by_name["web3-audit"]["command"] == "/es-web3-audit"
    # skills without an es-* wrapper carry no command
    picks = sp.pick(skill_hint="graphql-audit", endpoint="/graphql")
    assert picks[0]["command"] is None
