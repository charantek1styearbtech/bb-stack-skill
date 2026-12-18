#!/usr/bin/env python3
"""SessionStart hook: remind the operator to check scope before touching assets.

Claude Code passes the event payload as JSON on stdin. A hook that exits 0
with no output is "success with no decision" — the text is not surfaced. To
put a message in front of the user, print a JSON object with `systemMessage`;
to put it in Claude's context, use
`hookSpecificOutput.additionalContext`.

This script prints both: a visible system message and the same reminder as
context for the session.
"""

import json
import sys

MESSAGE = (
    "Bug bounty session started. Verify scope BEFORE any HTTP touch "
    "(run /scope <asset>), then /recon <target> to begin."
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
    # Drain stdin so the hook's writer never blocks on a full pipe.
    _drain_stdin()

    payload = {
        "systemMessage": MESSAGE,
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": MESSAGE,
        },
    }
    json.dump(payload, sys.stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
