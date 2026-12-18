#!/usr/bin/env python3
"""Stop hook: the end-of-hunt checklist.

Claude Code passes the event payload as JSON on stdin. Exiting 0 with no
output is "success with no decision" — the text is not surfaced. To put a
message in front of the user, print a JSON object with `systemMessage`.

The checklist is the one the toolkit's Critical Rules depend on: an
unvalidated finding must not be reported, and scope must be verified.
"""

import json
import sys

MESSAGE = (
    "Hunt complete. Checklist: findings saved to findings/? scope verified? "
    "reports in reports/? /validate run on every unvalidated lead?"
)


def _drain_stdin() -> None:
    """Consume the event payload if one is available, without ever blocking.

    Claude Code writes the hook payload as JSON on stdin and closes it, so a
    plain read would work — but a plain read also HANGS if stdin is a
    terminal or a pipe that stays open (running the script by hand, a cron
    job, a shell that keeps stdin attached). The payload is not needed by
    these hooks, so it is read opportunistically and otherwise ignored.
    """
    try:
        import select

        # Windows select() only works on sockets, so fall back to a
        # non-blocking read there.
        if hasattr(select, "select"):
            ready, _, _ = select.select([sys.stdin], [], [], 0.25)
            if not ready:
                return
        sys.stdin.read()
    except Exception:
        pass


def main() -> int:
    _drain_stdin()

    json.dump({"systemMessage": MESSAGE}, sys.stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
