#!/usr/bin/env python3
"""arena_audit.py — map the skill library against BB Arena's per-class grid.

BB Arena scores agents across 10 vulnerability classes. This repo's hunt-* skills
are organised by class too, so the two can be compared: for each arena class, which
skills claim it, and what is the measured evidence (eval runs) behind them.

That comparison is what makes a skill update defensible: a class with skills but no
measured runs, or a class the arena shows agents are weak at with no skill at all,
is a concrete gap — not a vibe.

Usage:
  arena_audit.py                       # human table
  arena_audit.py --json                # machine-readable
  arena_audit.py --results eval/results/*.jsonl   # attach measured solve rates
  arena_audit.py --assert-covered AC,AU           # CI: exit 1 if a class has no skill

The arena class letters follow the public board: AC AU IN CE SS BS IE LR SC AI.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILLS = os.path.join(os.path.dirname(REPO), "skills")
COMMANDS = os.path.join(os.path.dirname(REPO), "commands")

# Arena class -> the skill-name fragments that plausibly cover it.
ARENA_CLASSES = {
    "AC": ("access control", ["hunt-idor", "hunt-auth-bypass", "hunt-api-misconfig",
                              "hunt-shadow-api", "hunt-spa-api", "hunt-dispatch"]),
    "AU": ("auth & sessions", ["hunt-jwt-crypto", "hunt-session", "hunt-oauth",
                               "hunt-mfa-bypass", "hunt-saml", "hunt-forgot-password",
                               "hunt-ato"]),
    "IN": ("injection", ["hunt-sqli", "hunt-nosqli", "hunt-ssti", "hunt-xxe",
                         "hunt-crlf", "hunt-ldap", "hunt-html-injection"]),
    "CE": ("code execution", ["hunt-rce", "hunt-deserialization", "hunt-file-upload",
                              "hunt-lfi", "hunt-exceptional-conditions"]),
    "SS": ("server-side", ["hunt-ssrf", "hunt-http-smuggling", "hunt-host-header",
                           "hunt-cache-poison", "oob"]),
    "BS": ("browser-side", ["hunt-xss", "hunt-csrf", "hunt-dom", "hunt-cors",
                            "hunt-clickjacking", "domxss", "hunt-html-injection"]),
    "IE": ("infra & edge", ["hunt-k8s", "cicd-security", "cloud-pentest",
                            "hunt-cloud-misconfig", "hunt-cicd"]),
    "LR": ("logic & races", ["hunt-business-logic", "hunt-race-condition"]),
    "SC": ("secrets & crypto", ["secrets-hunt", "hunt-jwt-crypto", "jwt-scan",
                                "hunt-source-leak"]),
    "AI": ("AI agents", ["hunt-llm-ai", "llm-redteam", "agentic-app-audit",
                         "mcp-server-audit", "llm-app-audit"]),
}


def installed_skills() -> set[str]:
    if not os.path.isdir(SKILLS):
        return set()
    return {n for n in os.listdir(SKILLS)
            if os.path.isfile(os.path.join(SKILLS, n, "SKILL.md"))}


def installed_commands() -> set[str]:
    """Commands are first-class capability too (e.g. /oob, /cors, /jwt-scan).
    A class is covered if either a skill or a matching command provides it."""
    if not os.path.isdir(COMMANDS):
        return set()
    return {n[:-3] for n in os.listdir(COMMANDS) if n.endswith(".md")}


def measured(results_glob: str) -> dict[str, dict]:
    """Fold eval jsonl files into per-skill-fragment solve counts, when present.

    Keys are challenge keys; we map them to classes only if the challenge carries a
    `category`, which the eval harness records.
    """
    out: dict[str, dict] = {}
    for path in glob.glob(results_glob):
        try:
            for line in open(path, encoding="utf-8"):
                line = line.strip()
                if not line:
                    continue
                r = json.loads(line)
                cat = (r.get("category") or "").upper()
                if not cat:
                    continue
                d = out.setdefault(cat, {"runs": 0, "solved": 0})
                d["runs"] += 1
                d["solved"] += 1 if r.get("solved") else 0
        except (OSError, json.JSONDecodeError):
            continue
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Map skills against the BB Arena class grid.")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--results", default=os.path.join(REPO, "eval", "results", "*.jsonl"))
    ap.add_argument("--assert-covered", default=None,
                    help="comma list of class letters that must have >=1 skill")
    args = ap.parse_args(argv)

    have = installed_skills() | installed_commands()
    meas = measured(args.results)
    rows = []
    for letter, (label, fragments) in ARENA_CLASSES.items():
        covered = [f for f in fragments if f in have]
        missing = [f for f in fragments if f not in have]
        m = meas.get(label.upper()) or meas.get(letter)
        rows.append({
            "class": letter,
            "label": label,
            "skills_present": covered,
            "skills_missing": missing,
            "coverage": "full" if not missing else ("partial" if covered else "none"),
            "measured": m,
        })

    if args.json:
        print(json.dumps(rows, indent=2))
    else:
        print(f"{'cls':3} {'class':16} {'cov':8} present / missing")
        print("-" * 84)
        for r in rows:
            pres = ",".join(r["skills_present"]) or "-"
            miss = ",".join(r["skills_missing"])[:40]
            print(f"{r['class']:3} {r['label']:16} {r['coverage']:8} {pres}")
            if r["skills_missing"]:
                print(f"{'':3} {'':16} {'':8} missing: {miss}")
            if r["measured"]:
                mm = r["measured"]
                print(f"{'':3} {'':16} {'':8} measured: {mm['solved']}/{mm['runs']} solved")
        gaps = [r["class"] for r in rows if r["coverage"] == "none"]
        print("-" * 84)
        print(f"classes with zero skill coverage: {', '.join(gaps) or 'none'}")

    if args.assert_covered:
        need = {c.strip().upper() for c in args.assert_covered.split(",") if c.strip()}
        uncovered = [r["class"] for r in rows if r["class"] in need and r["coverage"] == "none"]
        if uncovered:
            print(f"FAIL: required classes with no skill: {', '.join(uncovered)}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
