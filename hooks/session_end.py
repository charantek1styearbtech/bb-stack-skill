#!/usr/bin/env python3
"""SessionEnd hook: remind the operator to save findings before the session ends.

Claude Code passes the event payload as JSON on stdin. Exiting 0 with no
output is "success with no decision" — the text is not surfaced. To put a
message in front of the user, print a JSON object with `systemMessage`.

Note: SessionEnd hooks share a 1.5s budget across all of them, so this must
stay fast — no network, no heavy imports.
"""

import json
import sys

MESSAGE = (
    "Session ended. Save findings to findings/ and run /validate on any "
    "leads before the next session."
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
