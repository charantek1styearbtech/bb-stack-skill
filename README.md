# Bug Bounty Hunter — unified toolkit for Claude Code

**31 skills** · 63 slash commands · one plugin, two upstream projects fused.

| Layer | Upstream | What it contributes |
|---|---|---|
| **Execution** | [AwareXone / Agentic-Bug-Hunter](https://github.com/awarexone/Agentic-Bug-Hunter) | Recon tools, MCP servers, agents, the validation gate, the lead board, the report bundler, and a standalone CLI that works without Claude Code. |
| **Knowledge** | [ElementalSouls / Claude-BugHunter](https://github.com/elementalsouls/Claude-BugHunter) | general security skills (cloud, mobile, web3, OSINT, enterprise attack matrices), disclosed-report patterns, and the `cbh` terminal runner. (The former 58 `hunt-*` class skills were removed from this folder's Claude config 2026-12-16; recoverable from git history.) |

Claude Code remains the only AI reasoning engine. Everything else — recon,
hunting, validation, reporting, memory — is deterministic Python that runs
here.

---

## The one rule: a single source of truth

Both layers write to the **same** data root, so a lead surfaced by recon is
visible to the lead board, the swarm coordinator, the validator and the report
writer without a copy step.

```
recon/       <target>/            raw recon output (subdomains, URLs, params, JS)
findings/    <target>-<class>/    one folder per finding, with its evidence bundle
reports/                          submission-ready report drafts
memory/      leads/<target>.jsonl the lead board — every observation, with a status
memory/      hunt-memory/         cross-engagement journal, patterns, audit log
targets/                          engagement state (scope, arsenal map, evidence)
```

Resolution order (`bughunter/paths.py` is the canonical resolver):

1. `$BUGHUNTER_HOME` — explicit override
2. the repository root — the normal case for a clone
3. `~/.bughunter` — read-only install fallback

---

## Layout

```
bughunter/          execution layer (tools, MCP servers, agents, memory package)
engine/eng/         knowledge layer's deterministic orchestrator (scope, recon, state)
cbh/                terminal-native recon/classify/triage/report runner
commands/           63 slash commands (47 AwareXone + 16 ElementalSouls as es-*)
skills/             31 skills, one folder each, SKILL.md at the top
hooks/              PreToolUse guard / SessionStart / SessionEnd / Stop hooks
bin/python3         interpreter shim (python3 → python → py -3)
mcp/hackerone/      HackerOne MCP server (+ bughunter MCP under bughunter/mcp/)
.claude-plugin/     plugin.json + marketplace.json
tools/merge/        the one-off scripts used to build this merge
```

The pristine upstream clones live in a **sibling** directory,
`../claude-bug-bounty-vendor/`, not inside the plugin. They are kept for
provenance and diffing, but shipping them inside the plugin root would make
Claude Code discover each clone's own `.claude-plugin/` as a nested plugin —
which registered a second, duplicate set of session hooks.

> **Why `engine/eng/`?** The engine's modules are named `agent`, `engine`,
> `memory` and `verifier` — the same names the execution layer uses. Putting
> them in a package removes the collision; without it, `import engine` would
> silently resolve to whichever tree happened to be first on `sys.path`.

> **Why `bin/python3`?** `python3` is the POSIX name for the interpreter and
> does not exist on Windows. The commands and skills call `python3 ...` in
> ~130 places, so without a shim every one of those instructions fails on
> Windows. A plugin's `bin/` directory is on the Bash tool's PATH, so the
> shim makes them work everywhere. See the Windows section below.

---

## Install

```bash
# as a local plugin
claude --plugin-dir /path/to/claude-bug-bounty

# or register the marketplace and install
claude plugin marketplace add /path/to/claude-bug-bounty
claude plugin install bug-bounty-hunter
```

Then `/reload-plugins`. The skills, commands, agents, hooks and both MCP
servers load automatically.

**Optional** — HackerOne credentials, for private programs and your own
reports:

```bash
claude plugin config bug-bounty-hunter
```

---

## Use

```bash
/scope api.target.com          # deterministic scope check BEFORE any HTTP touch
/recon target.com              # recon -> routes every observation to a hunt-* skill
/hunt                          # work the highest-value untouched lead
/validate                      # the hard gate: only a verifier oracle marks a finding verified
/report                        # submission-ready report with the evidence bundle
```

ElementalSouls' commands keep their own names under an `es-` prefix
(`/es-scope`, `/es-autopilot`, `/es-diff`, …) so nothing collides with the
execution layer.

---

## Standalone CLI

The toolkit also works without Claude Code:

```bash
python bughunter/engine.py setup        # pick an AI provider (ollama / groq / ...)
python bughunter/engine.py recon <target>
python cbh/cli.py check <target>        # terminal-native classify/triage/report
```

`bughunter/engine.py` is the standalone AI CLI; `engine/eng/engine.py` is the
deterministic engagement orchestrator. They are different tools with
deliberately similar names.

### The legacy installers

`install.sh`, `install_tools.sh`, `uninstall.sh` and `uninstall_tools.sh` are
AwareXone's **legacy standalone** installers — they copy skills, commands,
agents and rules into `~/.claude/`, `~/.gemini/config`, `~/.agents/` and so
on, for harnesses that don't load Claude Code plugins.

They are **not** the plugin install path. If you installed this as a plugin,
you don't need them. Use them when you want the files on disk for another
harness, or when you want the `bughunter` command on your PATH:

```bash
./install.sh --agent claude      # copy into ~/.claude/
./install.sh --agent standalone  # install the `bughunter` command
./install_tools.sh               # install the external recon tools
```

Both need `bash`. On Windows, use Git Bash — the WSL launcher stub drops the
backslashes from Windows paths and the scripts cannot find their own files.

---

## Windows

This is a Windows-first checkout, and the upstream code was POSIX-only in
places. What was fixed:

- **`python3` does not exist on Windows.** The Windows Python installer
  creates only `python.exe`, never `python3.exe`, so every POSIX-shaped
  invocation failed — including the session hooks
  (`/usr/bin/bash: python3: command not found`) and the ~150 `python3 ...`
  calls in the commands and skills.

  `tools/merge/install_python3_alias.py` installs `python3.exe` as a copy of
  `python.exe` **inside the install directory** — a Python executable
  resolves its stdlib from the directory it lives in, so a sibling copy is
  what makes `import json` work. A copy elsewhere would not resolve the
  stdlib, and a `.cmd` shim would not be exec-able by Git Bash.

  **Re-run it after any Python upgrade or repair** — the installer owns that
  directory and will remove the alias.

  The plugin also ships `bin/python3`, a shim that resolves `python3`, then
  `python`, then `py -3`, for machines where no `python3` exists at all; and
  the shell scripts use `$PY` (resolved by `bughunter/tools/_python.sh`) for
  the same reason.
- **The MCP servers were launched with `python3`**, so both failed to start
  (`CONNECTION_CLOSED`). An MCP server's `command` is spawned directly with
  no shell, so there is no way to express "python3 on POSIX, python on
  Windows" in one string. They now launch through `uv`, which ships a native
  binary everywhere and resolves the interpreter itself — the convention
  Anthropic's own plugins use for Python MCP servers.
- **`bash` on Windows is usually the WSL launcher stub**, which drops the
  backslashes from a Windows path argument (`C:\Users\me\x.sh` ->
  `CUsersmex.sh`), so shell scripts silently failed to run. Git Bash is
  preferred where it exists.
- **`fcntl` is POSIX-only** — `bughunter/memory/_filelock.py` provides a
  Windows equivalent backed by `msvcrt`, with locks taken on a **sidecar**
  file because a Windows byte-range lock on the data file would block
  concurrent readers (POSIX `flock` does not).
- **`os.setsid` is POSIX-only** — `hunt.py` passed it to every `Popen`, so
  the core hunting tool crashed on Windows.
- **Windows consoles default stdout to cp1252**, so any tool printing a
  check mark or an arrow died with `UnicodeEncodeError`. The tools now force
  UTF-8 on stdout/stderr.
- **`read_text()` without an encoding** decoded with the locale codec, so
  reading any UTF-8 file crashed. Now pinned to UTF-8.
- Every tool resolves the shared data root **by file path**, so it works
  whether it runs as a script (`python bughunter/tools/lead_board.py`) or is
  imported as a package. The `memory` code package is likewise resolved by
  path, because the repository root has a `memory/` *data* directory that
  Python would otherwise treat as a namespace package and shadow it with.
- The engine modules run both as a package (`python -m eng.engine`) and as a
  script (`python engine/eng/engine.py`).
- **The two layers write different lead schemas** into the same shared
  ledger. The reader normalises both, so a lead surfaced by either layer is
  visible to the board.

---

## Tests

```bash
python -m pytest tests/ engine/ -q
```

**2050 passed, 8 skipped** on Windows and on Linux.

Eight tests skip because they need symlinks, which are a privileged
operation on Windows (`WinError 1314` without Developer Mode).

The suite runs on Windows because the POSIX assumptions were fixed rather
than skipped: the shell tests use a helper (`tests/bash_helper.py`) that
prefers Git Bash over the WSL launcher stub, subprocess output is decoded as
UTF-8, and the permission checks assert what the platform can actually
express. Upstream CI only ever ran on Ubuntu.

---

## Attribution and licenses

This is a derived work. Both upstream projects are MIT licensed, and their
original notices are preserved:

- `licenses/LICENSE-AwareXone.txt`
- `licenses/LICENSE-ElementalSouls.txt`
- `licenses/ElementalSouls-LICENSE-CONTENT.txt`
- `licenses/ElementalSouls-NOTICE.txt`

Upstream documentation, changelogs and issue history are kept under
`docs/awarexone/` and `docs/elementalsouls/`. The pristine clones are in
the sibling directory `../claude-bug-bounty-vendor/`.
