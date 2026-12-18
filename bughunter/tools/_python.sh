# ---------------------------------------------------------------------------
# Resolve a Python interpreter into $PY.
#
# `python3` is the POSIX name and does not exist on Windows, where the
# interpreter is `python` (and the launcher is `py -3`). Every script here
# calls "$PY ..." instead of "python3 ...", so the workflow runs on every
# platform.
#
# Set PY_BIN to override, e.g. PY_BIN="/usr/local/bin/python3.12".
#
# NOTE: $PY may be TWO words ("py -3"), so it is used UNQUOTED as
# `"$PY"` would pass it to exec as a single filename. Every call site uses
# $PY (unquoted) rather than "$PY" for that reason.
# ---------------------------------------------------------------------------
if [ -z "${PY:-}" ]; then
    if [ -n "${PY_BIN:-}" ]; then
        PY="$PY_BIN"
    elif command -v python3 >/dev/null 2>&1; then
        PY="python3"
    elif command -v python >/dev/null 2>&1; then
        PY="python"
    elif command -v py >/dev/null 2>&1; then
        PY="py -3"
    else
        echo "ERROR: no Python interpreter found (tried python3, python, py -3)." >&2
        echo "       Install Python 3.10+ and make sure it is on PATH." >&2
        exit 127
    fi
    export PY
fi
