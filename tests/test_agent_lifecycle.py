"""agent_lifecycle.py — stale-agent detection for the bb-stack task registry.

Pins: fresh running tasks healthy; silent running tasks stale with the
right action (retire+requeue vs park at attempt cap); starved queued tasks
escalate their dependency; terminal tasks ignored; duplicate idempotency
keys flagged; missing heartbeat flagged.
"""

from datetime import datetime, timedelta, timezone

import agent_lifecycle as al

NOW = datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc)


def _task(**kw):
    base = {"id": "T-1", "agent": "bb-specialist:xss", "status": "running"}
    base.update(kw)
    return base


def _ago(minutes):
    return (NOW - timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%SZ")


def test_fresh_running_is_healthy():
    result = al.evaluate([_task(heartbeat_at=_ago(5))], now=NOW)
    assert result["stale_count"] == 0
    assert result["healthy_count"] == 1


def test_silent_running_retires_and_requeues():
    result = al.evaluate([_task(heartbeat_at=_ago(47), attempt_count=1)], now=NOW)
    assert result["stale_count"] == 1
    entry = result["stale"][0]
    assert entry["action"] == "retire_and_requeue"
    assert entry["minutes_silent"] == 47.0


def test_attempt_cap_parks_lead():
    result = al.evaluate([_task(heartbeat_at=_ago(90), attempt_count=2)], now=NOW)
    assert result["stale"][0]["action"] == "park_lead"


def test_starved_queued_escalates_dependency():
    result = al.evaluate(
        [_task(status="queued", queued_at=_ago(120))], now=NOW)
    assert result["stale"][0]["action"] == "escalate_dependency"


def test_terminal_tasks_ignored():
    tasks = [_task(status="done", heartbeat_at=_ago(9999)),
             _task(id="T-2", status="killed", heartbeat_at=_ago(9999))]
    result = al.evaluate(tasks, now=NOW)
    assert result["stale_count"] == 0


def test_missing_heartbeat_flagged():
    result = al.evaluate([_task()], now=NOW)
    assert result["stale_count"] == 1
    assert "no heartbeat" in result["stale"][0]["reason"]


def test_duplicate_idempotency_key_flagged():
    tasks = [_task(heartbeat_at=_ago(1), idempotency_key="K1"),
             _task(id="T-2", heartbeat_at=_ago(1), idempotency_key="K1")]
    result = al.evaluate(tasks, now=NOW)
    assert result["stale_count"] == 1
    assert result["stale"][0]["action"] == "cancel_duplicate"
    assert result["stale"][0]["task_id"] == "T-2"


def test_custom_thresholds():
    result = al.evaluate([_task(heartbeat_at=_ago(25))], now=NOW,
                         running_minutes=20)
    assert result["stale_count"] == 1
    result = al.evaluate([_task(heartbeat_at=_ago(25))], now=NOW,
                         running_minutes=60)
    assert result["stale_count"] == 0
