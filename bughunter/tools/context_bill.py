#!/usr/bin/env python3
"""context_bill.py — measure the passive context cost of the skill library.

gstack's core insight: skills are not free. Each skill's frontmatter is injected
into the session at start, so 100 skills means a permanent tax on every turn
before you have done a single thing. This tool computes that tax and lets you
define a small "core" set that is always on, with the rest opted in.

Usage:
  context_bill.py                      # bill for every skill, biggest first
  context_bill.py --json               # machine-readable
  context_bill.py --core core.txt      # compare core set vs full library
  context_bill.py --assert-max 8000    # CI gate: exit 1 if total exceeds N tokens

Token estimate is chars/4 — the same rough ratio used for English prose and
frontmatter. It is an estimate, not a tokenizer; treat it as a budget signal.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILLS = os.path.join(os.path.dirname(REPO), "skills")

FM_RE = re.compile(r"^---\n(.*?)\n---\n", re.S)


def _estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def read_frontmatter(path: str) -> str:
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            head = fh.read(4000)
    except OSError:
        return ""
    m = FM_RE.match(head)
    return m.group(0) if m else ""


def collect() -> list[dict]:
    rows = []
    if not os.path.isdir(SKILLS):
        return rows
    for name in sorted(os.listdir(SKILLS)):
        skill_md = os.path.join(SKILLS, name, "SKILL.md")
        if not os.path.isfile(skill_md):
            continue
        fm = read_frontmatter(skill_md)
        rows.append({
            "skill": name,
            "frontmatter_chars": len(fm),
            "tokens": _estimate_tokens(fm),
        })
    return rows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Measure the passive context bill of the skill library.")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--core", help="file with one core skill name per line")
    ap.add_argument("--assert-max", type=int, default=None,
                    help="exit 1 if total estimated tokens exceed this")
    ap.add_argument("--top", type=int, default=0, help="show only the N most expensive")
    args = ap.parse_args(argv)

    rows = collect()
    total = sum(r["tokens"] for r in rows)
    rows.sort(key=lambda r: -r["tokens"])

    core_rows = None
    if args.core:
        try:
            with open(args.core, encoding="utf-8") as fh:
                core = {ln.strip() for ln in fh if ln.strip() and not ln.startswith("#")}
        except OSError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        core_rows = [r for r in rows if r["skill"] in core]
        missing = sorted(core - {r["skill"] for r in rows})
        if missing:
            print(f"warning: core names not found: {', '.join(missing)}", file=sys.stderr)

    if args.json:
        out = {"skills": len(rows), "total_tokens": total, "rows": rows}
        if core_rows is not None:
            out["core"] = {
                "skills": len(core_rows),
                "total_tokens": sum(r["tokens"] for r in core_rows),
            }
        print(json.dumps(out, indent=2))
    else:
        shown = rows[: args.top] if args.top else rows
        print(f"{'skill':40} {'fm chars':>9} {'~tokens':>8}")
        print("-" * 60)
        for r in shown:
            print(f"{r['skill']:40} {r['frontmatter_chars']:>9} {r['tokens']:>8}")
        if args.top and args.top < len(rows):
            print(f"... {len(rows) - args.top} more")
        print("-" * 60)
        print(f"{'TOTAL':40} {'':>9} {total:>8}   ({len(rows)} skills)")
        if core_rows is not None:
            core_total = sum(r["tokens"] for r in core_rows)
            pct = (100 * core_total / total) if total else 0
            print(f"{'CORE SET':40} {'':>9} {core_total:>8}   "
                  f"({len(core_rows)} skills, {pct:.0f}% of full)")

    if args.assert_max is not None and total > args.assert_max:
        print(f"\nFAIL: context bill {total} tokens exceeds --assert-max {args.assert_max}",
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
