# Changelog

All notable changes to the unified bug-bounty toolkit.

This project is a merge of two upstream projects. Their own changelogs are
preserved verbatim:

- `docs/awarexone/CHANGELOG.md` — Agentic-Bug-Hunter
- `docs/elementalsouls/CHANGELOG.md` — Claude-BugHunter

---

## [1.0.1] — 2026-12-11

Fixes the regressions the merge left in each side's checks, plus the
command-slot conflict that stopped Claude Code's built-in diff panel.

### Fixed

- **Command names no longer squat on Claude Code built-ins.** The 16
  ElementalSouls commands were renamed `diff.md` → `es-diff.md` during
  the merge, but their frontmatter `name:` still claimed the bare name.
  Claude Code registers a command under its `name:` when one is present,
  and that name is a global slot — so `es-diff.md` refused the built-in
  diff panel, and `/recon`, `/hunt`, `/scope`, `/report`, `/triage` and
  `/validate` were shadowed the same way. Every `es-*` command now
  declares the name that matches its filename.
- **CI paths updated for the merged tree.** `engine/skill_map.py` moved to
  `engine/eng/skill_map.py`; the generated skill catalog moved to
  `docs/elementalsouls/skills.md`; `check_doc_counts.py` no longer
  crashes on the files that moved into `docs/elementalsouls/`, and it
  counts each doc against the basis it actually uses (the merged
  product's numbers for the repo-root docs, the upstream's own numbers
  for the snapshot).
- **Skill descriptions rebuilt.** The merge concatenated both upstreams'
  descriptions for the 9 skills that exist in both, joined by an
  "Unified with the ElementalSouls knowledge layer — includes:" bridge,
  giving ~2x the intended length. They were also JSON-escaped, so an em
  dash was the six literal characters `—`. Both are fixed; 3 skills
  that had grown past the 1024-char limit Codex rejects are under it again.
- **Every skill declares `sources:`.** The 17 AwareXone skills never
  carried the field that ElementalSouls' linting rule requires. Three of
  them use a YAML block scalar for their description, where a naive
  insertion lands the key *inside* the block and Claude Code then loads
  the skill with no metadata at all.
- **`commands/README.md` no longer registers as a `/README` command.** It
  moved to `docs/commands.md`.
- **The `telegram` MCP server is defined in one scope.** It was defined in
  both the user and local scopes with different endpoints, so OAuth tokens
  did not carry between them.

### Added

- `tests/test_command_names.py` — a command's declared name must match its
  filename, no two commands may share a name, and no command may claim a
  Claude Code built-in.
- `tests/test_skill_frontmatter.py` — every skill's frontmatter is checked
  with a real YAML parser, so a block scalar that swallows a key is caught.

---

## [1.0.0] — 2026-12-10

The first release of the unified product: AwareXone's execution layer and
ElementalSouls' knowledge layer, flattened into one tree with one data root.

### Added

- **101 skills** in a single `skills/` directory — the 25 AwareXone skills plus
  the 85 ElementalSouls skills, with the 9 name collisions merged (AwareXone's
  body first, ElementalSouls' knowledge appended under
  `## Extended patterns — ElementalSouls knowledge layer`).
  `skills/bug-bounty/` is a router that dispatches to either layer rather
  than a ~157 KB hot-path skill.
- **59 slash commands** in a flat `commands/` directory. The 43 AwareXone
  commands keep their canonical names (`/recon`, `/hunt`, `/triage`,
  `/validate`, `/report`, …); the 16 ElementalSouls commands are prefixed
  `es-` so nothing collides.
- **9 agents**, registered explicitly as `.md` files in the plugin manifest
  (the manifest schema does not accept a directory for `agents`).
- **3 session hooks** — `SessionStart`, `SessionEnd`, `Stop` — in the nested
  form the hook schema requires, each backed by a small Python script that
  emits `systemMessage` so the text actually reaches the user.
- **2 MCP servers**: `hackerone` (program scope, reports) and `bughunter`
  (25 tools: recon, hunt, scope, memory, leads, report stubs).
- **One shared data root**, resolved by `bughunter/paths.py`:
  `$BUGHUNTER_HOME` → the repository root → `~/.bughunter`. Both layers write
  to the same `recon/`, `findings/`, `reports/`, `memory/leads/` and
  `targets/`.
- A unified `.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json`
  (`claude plugin validate` passes; both upstream manifests did not).
- `README.md`, `CHANGELOG.md`, `pyproject.toml` (exposing the `bughunter`,
  `bughunter-agent` and `cbh` console scripts) and a merged `.gitignore`.

### Fixed

Upstream defects carried in by the merge, and platform defects that made the
toolkit unusable on Windows:

- **`fcntl` is POSIX-only.** Six core modules (`lead_board`, `rotation`,
  `hunt_journal`, `pattern_db`, `audit_log`, `evidence`) could not be
  imported on Windows at all — including the lead board that Critical Rule 6
  depends on. `bughunter/memory/_filelock.py` provides a Windows equivalent
  backed by `msvcrt`.
- **Windows byte-range locks are mandatory.** `msvcrt.locking` blocks *any*
  other open of the locked file, including a plain read, whereas POSIX
  `flock` is advisory. Locking the data file therefore made every evidence
  write fail with `PermissionError` (it re-reads the log to compute the
  hash-chain tail while holding the lock). Locks now live on a sidecar
  `<file>.lock`, so writers serialise and readers never block.
- **Rotation raced with concurrent writers.** On Windows an open file cannot
  be renamed, so `os.replace()` failed with WinError 32 against the writer's
  own handle. Rotation and append now share one lock, and the rotation runs
  before the data file is opened. A rotation that cannot win the rename is
  skipped rather than failing the append and losing the record.
- **The data root was unreachable in script mode.** `from paths import
  data_home` only resolves when `bughunter/` is on `sys.path`, so running
  `python bughunter/tools/lead_board.py` silently resolved the wrong root
  and reported "no leads" against an empty directory. Every tool now
  resolves the root by file path.
- **The `memory` code package was shadowable.** The repository root has a
  `memory/` *data* directory, which Python treats as a PEP 420 namespace
  package; `import memory` could resolve to the data directory instead of the
  code. Siblings are now resolved by file path, and the module cache is
  shared so exception classes stay identical across the package.
- **`engine/engine.py` had a syntax error** introduced during the merge (a
  stray comment fragment on a `return`), which broke the whole engine suite.
- **Top-level module name collisions.** `agent`, `engine`, `memory` and
  `verifier` existed in both layers; with both trees on `sys.path` the winner
  depended on path order. The engine implementation moved to `engine/eng/`,
  so it imports as `eng.*` and cannot collide.
- **Plugin manifests did not validate.** The AwareXone manifest pointed
  `agents` at a directory (the schema accepts `.md` files only) and used a
  `repository` object where a string is required; the ElementalSouls manifest
  put the marketplace-only `owner` key in `plugin.json`. The hook file used
  the flat form, which never fires. All corrected.
- **`pip install trufflehog3`** in the `web2-recon` skill — a supply-chain
  trap (that PyPI name is a different project from TruffleSecurity's
  `trufflehog`). The skill now points at the real tool.
- **Docs path drift.** Four scripts still referenced `docs/skills.md` and
  `docs/disclosed-reports/` after the merge moved them under
  `docs/elementalsouls/`, so the skill lint and citation-count checks
  silently passed on nothing.

### Changed

- The engine's modules are importable as `eng.*` and still run directly:
  `python engine/eng/engine.py` and `python -m eng.engine` both work.
- `pyproject.toml` now exposes one package with three console scripts.
- The plugin is named `bug-bounty-hunter` (`claude-bug-bounty` is reserved
  by Anthropic).

### Known limitations

Some upstream tests assume a POSIX host and fail on Windows for reasons that
predate this merge: they shell out to `bash`, assert POSIX permission bits,
create symlinks, or measure append throughput against a budget tuned for
Linux. Upstream CI only ever ran on Ubuntu. See the README.

---

## [1.0.1] — 2026-12-10

Windows portability, and the MCP servers actually connecting.

### Fixed

- **Both MCP servers failed to start** (`CONNECTION_CLOSED`). The manifest
  launched them with `python3`, which does not exist on Windows. An MCP
  server's `command` is spawned directly with no shell and must be a bare
  name or an absolute path, so "python3 on POSIX, python on Windows" cannot
  be expressed in one string. They now launch through `uv`, which ships a
  native binary on every platform and resolves the interpreter itself — the
  convention Anthropic's own plugins use for Python MCP servers. The servers
  also carry PEP 723 inline metadata, so `uv` provisions their dependencies
  (`mcp`) for a user who does not have it.
- **`python3 ...` failed in ~130 places.** Every command and skill that
  invokes `python3` was broken on Windows, and so were the session hooks
  (`/usr/bin/bash: python3: command not found`). The Windows Python installer
  creates only `python.exe`, never `python3.exe`.
  `tools/merge/install_python3_alias.py` now installs `python3.exe` as a copy
  of `python.exe` INSIDE the install directory — a Python executable resolves
  its stdlib from the directory it lives in, so a sibling copy is the only
  construction that works (a copy elsewhere cannot find the stdlib, and a
  `.cmd` shim is not exec-able by Git Bash). Re-run that script after any
  Python upgrade or repair.
  The plugin also keeps `bin/python3`, a shim that resolves `python3`, then
  `python`, then `py -3`, for machines with no `python3` at all; a plugin's
  `bin/` directory is on the Bash tool's PATH, so the call sites did not have
  to be rewritten.
- **The shell scripts called `python3` too** (~70 sites across 19 scripts).
  They now use `$PY`, resolved once by `bughunter/tools/_python.sh`.
- **`bash` on Windows is usually the WSL launcher stub**, which drops the
  backslashes from a Windows path argument (`C:\Users\me\x.sh` ->
  `CUsersmex.sh`), so shell scripts silently failed to run. Git Bash is
  preferred where it exists, in `hunt.py` and in the test suite.
- **`os.setsid` is POSIX-only.** `hunt.py` passed it to every `Popen`, so the
  core hunting tool crashed on Windows.
- **Windows consoles default stdout to cp1252**, so any tool printing a
  check mark or an arrow died with `UnicodeEncodeError`. The tools now force
  UTF-8 on stdout/stderr.
- **`read_text()` without an encoding** decoded with the locale codec, so
  reading any UTF-8 file crashed. Now pinned to UTF-8 across the suite.
- **The two layers write different lead schemas** into the same shared
  ledger (AwareXone: `skill`/`evidence`; ElementalSouls: `type`/`detail`),
  so the board raised `KeyError` on the other's leads. The reader now
  normalises both.
- **`install.sh --agent standalone` reported failure on Windows** even though
  the command was installed: Git Bash's `ln -s` copies the file instead of
  symlinking it (creating a Windows symlink is privileged), and the
  verification only accepted a symlink.
- **The OSINT dashboard aborted the connection instead of answering.** A
  request rejected before its body was read (bad `Content-Length`, or a
  forbidden `Host`/`Origin`) left the client's bytes in the socket's receive
  buffer, so closing the connection sent TCP RST instead of FIN and the
  client saw `WSAECONNABORTED` (WinError 10053) rather than the 400/403.
  The body is now drained without blocking. This was making the dashboard
  tests flaky.
- **The session hooks failed** with "python3: command not found". They now
  call `python3` directly, and read their stdin non-blockingly —
  `json.load(sys.stdin)` hung forever if stdin was a terminal or a pipe that
  stayed open (running a hook by hand, a cron job, a shell keeping stdin
  attached).
- **The memory files were world-readable on Windows.** `os.open(..., 0o600)`
  sets the mode only at creation, and Windows ignores it, so the files kept
  the default 0o666 — and they hold recon URLs, request tokens and session
  cookies. The mode is now set explicitly.
- `scripts/setup_harness_mcp.py` and `mcp_config.json` launched the HackerOne
  MCP server with `python3` too.

### Added

- `bin/python3` — the interpreter shim (and the note about the recursion
  trap that makes it skip itself when searching for a real `python3`).
- `tools/merge/install_python3_alias.py` — installs `python3.exe` next to
  `python.exe` so POSIX-shaped `python3 ...` works on Windows. Re-run it
  after any Python upgrade or repair.
- `bughunter/tools/_python.sh` and `scripts/_python.sh` — the `$PY`
  resolver for the shell scripts.
- `tests/bash_helper.py` — locates a bash that can run Windows-path scripts.
- `tools/merge/` — the one-off scripts used to build this merge, kept so the
  transformation is reproducible.

### Changed

- The test suite now runs on Windows: **1737 passed, 8 skipped** (the skips
  need symlinks, which are privileged on Windows). Upstream's suite failed
  84 tests here for the same reasons.
