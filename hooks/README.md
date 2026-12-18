# Hooks

Claude Code hook configuration for the bug bounty toolkit.

| File | Purpose |
|:---|:---|
| `hooks.json` | Hook definitions — SessionStart / SessionEnd / Stop reminders |
| `session_start.py` | Reminds the operator to verify scope before any HTTP touch |
| `session_end.py` | Reminds the operator to save findings and validate leads |
| `stop.py` | The end-of-hunt checklist |

## Shape

The hook file uses the **nested** form the schema requires:

```json
{"hooks": {"SessionStart": [{"matcher": "startup|resume|clear",
  "hooks": [{"type": "command", "command": "..."}]}]}}
```

The flat form (`{"command": "..."}` with no `hooks` array) validates but never
fires. Both upstreams shipped the flat form.

## The interpreter

The hook commands call `python3` directly:

```json
"command": "python3 \"${CLAUDE_PLUGIN_ROOT}/hooks/session_start.py\""
```

`python3` is the POSIX name. The Windows Python installer creates only
`python.exe`, so on Windows the alias is installed by
`tools/merge/install_python3_alias.py` — re-run it after any Python upgrade
or repair. The plugin also ships `bin/python3` (a shim resolving `python3`,
then `python`, then `py -3`) for machines with no `python3` at all; a
plugin's `bin/` directory is on the Bash tool's PATH.

## stdin

The scripts drain stdin without blocking. `json.load(sys.stdin)` waits for
EOF, so it hangs forever if stdin is a terminal or a pipe that stays open —
which happens whenever a hook is run by hand rather than by Claude Code.

Hooks are loaded automatically by Claude Code from the plugin's `hooks/`
directory; `install.sh` is for the legacy standalone install, not for the
plugin.
