#!/usr/bin/env python3
"""agent_lifecycle.py — stale-agent detection for bb-stack task registries.

The Stale Agent Manager (bb-stale-manager) sweeps the task list each CSO
iteration. This tool is its deterministic core: given bb-stack.json tasks
with heartbeat timestamps, decide which running agents are stale (silent
too long), which queued tasks are starved (dependency likely stuck), and
what the CSO should do — retire+requeue, escalate the dependency, or park
the lead (attempt cap). It never mutates state; the CSO executes.

    python3 agent_lifecycle.py check recon/<target>/bb-stack.json
    python3 agent_lifecycle.py check recon/<target>/bb-stack.json --running-minutes 20 --strict

Advisory by default (exit 0); --strict exits 1 when stale work is found,
for harnesses that want the sweep to gate spawning.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone

TERMINAL = {"done", "killed", "blocked", "replaced", "superseded", "cancelled"}
ACTIVE = {"running", "queued"}


def _parse(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        return datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except ValueError:
        return None


def _last_beat(task: dict) -> datetime | None:
    return (_parse(task.get("heartbeat_at")) or _parse(task.get("updated_at"))
            or _parse(task.get("started_at")) or _parse(task.get("queued_at"))
            or _parse(task.get("created_at")))


def evaluate(tasks: list[dict], now: datetime | None = None,
             running_minutes: float = 30, queued_minutes: float = 60,
             max_attempts: int = 3) -> dict:
    """Classify tasks: stale-running, starved-queued, or healthy.

    Actions: retire_and_requeue (fresh instance, same idempotency key) when
    attempts remain; park_lead at the attempt cap; escalate_dependency for
    starved queued tasks (the blocker is upstream, not this worker).
    """
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    stale, healthy = [], 0
    # duplicate idempotency keys among active tasks: only first is legitimate
    seen_keys: dict[str, str] = {}
    for task in tasks or []:
        status = str(task.get("status") or "").lower()
        key = task.get("idempotency_key") or task.get("id")
        if status in ACTIVE and key:
            if key in seen_keys:
                stale.append({
                    "task_id": task.get("id"), "agent": task.get("agent"),
                    "status": status, "minutes_silent": None,
                    "action": "cancel_duplicate",
                    "reason": f"duplicate idempotency_key {key} (canonical: {seen_keys[key]})",
                })
                continue
            seen_keys[key] = task.get("id")
        if status not in ACTIVE:
            healthy += 1
            continue
        beat = _last_beat(task)
        if beat is None:
            stale.append({
                "task_id": task.get("id"), "agent": task.get("agent"),
                "status": status, "minutes_silent": None,
                "action": "escalate_dependency" if status == "queued" else "retire_and_requeue",
                "reason": "no heartbeat timestamp on active task",
            })
            continue
        minutes = (now - beat).total_seconds() / 60.0
        limit = running_minutes if status == "running" else queued_minutes
        if minutes <= limit:
            healthy += 1
            continue
        attempts = int(task.get("attempt_count") or 0)
        if status == "queued":
            action = "escalate_dependency"
            reason = f"queued {minutes:.0f}m (>{limit:.0f}m) — dependency likely stuck"
        elif attempts + 1 >= max_attempts:
            action = "park_lead"
            reason = (f"running silent {minutes:.0f}m (>{limit:.0f}m) and "
                      f"attempt {attempts + 1}/{max_attempts} — park the lead")
        else:
            action = "retire_and_requeue"
            reason = f"running silent {minutes:.0f}m (>{limit:.0f}m), attempts remain"
        stale.append({
            "task_id": task.get("id"), "agent": task.get("agent"),
            "status": status, "minutes_silent": round(minutes, 1),
            "action": action, "reason": reason,
        })
    return {
        "checked_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "stale": stale,
        "stale_count": len(stale),
        "healthy_count": healthy,
        "running_minutes": running_minutes,
        "queued_minutes": queued_minutes,
        "max_attempts": max_attempts,
    }


def main(argv: list[str] | None = None) -> int:
    for _s in (sys.stdout, sys.stderr):
        try:
            _s.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(
        description="Stale-agent sweep for a bb-stack state file (advisory).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    pc = sub.add_parser("check", help="evaluate tasks in a bb-stack.json")
    pc.add_argument("state_file")
    pc.add_argument("--running-minutes", type=float, default=30)
    pc.add_argument("--queued-minutes", type=float, default=60)
    pc.add_argument("--max-attempts", type=int, default=3)
    pc.add_argument("--strict", action="store_true",
                    help="exit 1 when stale work is found")
    pc.add_argument("--json", dest="as_json", action="store_true")
    args = ap.parse_args(argv)

    with open(args.state_file, encoding="utf-8") as fh:
        state = json.load(fh)
    result = evaluate(state.get("tasks") or [], running_minutes=args.running_minutes,
                      queued_minutes=args.queued_minutes, max_attempts=args.max_attempts)
    if args.as_json:
        print(json.dumps(result, indent=2))
    elif result["stale"]:
        print(f"[!] {result['stale_count']} stale task(s) of "
              f"{result['stale_count'] + result['healthy_count']} checked:")
        for s in result["stale"]:
            print(f"  {s['task_id']} ({s['agent']}, {s['status']}) -> {s['action']}: {s['reason']}")
    else:
        print(f"[+] no stale agents ({result['healthy_count']} checked)")
    return 1 if (args.strict and result["stale_count"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
