"""Test package for the unified bug-bounty toolkit.

This `__init__.py` is deliberate, not decorative.

Two problems it solves:

1. **Name shadowing.** Some Python distributions install a top-level `tests`
   package into site-packages. A directory without `__init__.py` is only a
   PEP 420 *namespace* package, so it loses to that regular package and
   `from tests.benchmark import demo` silently imports the WRONG `tests`.
   Making `tests/` a regular package means it wins.

2. **Test-module basename collisions.** pytest keys test modules by
   BASENAME. The two upstream suites each ship a `test_verifier.py` (the
   AwareXone report gate and the ElementalSouls evidence verifier), and
   `test_triage.py` exists in both `tests/` and `scripts/`. With `tests/` as
   a package, its modules are imported as `tests.test_verifier` and no longer
   collide with the top-level `test_verifier` from `engine/`.

Note: `engine/` deliberately does NOT get an `__init__.py`. The engine
implementation lives in `engine/eng/`, and naming the directory `engine` as a
package would collide with `bughunter/engine.py` (the standalone AI CLI) on
`sys.path`.
"""
