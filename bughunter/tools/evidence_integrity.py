#!/usr/bin/env python3
"""Evidence integrity — hash manifests for PoC bundles (provenance that survives).

An Evidence Auditor (and the verifier) should be able to prove the evidence
in a bundle is the evidence that was captured — not edited after the fact.
This module builds a sha256 manifest over bundle files and verifies a bundle
against its manifest. It never modifies evidence; `build` only writes the
manifest sidecar (`evidence_manifest.json`) it is asked to write.

    python3 evidence_integrity.py build <bundle_dir>
    python3 evidence_integrity.py check <bundle_dir> [--manifest evidence_manifest.json]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timezone

DEFAULT_FILES = ("bundle.json", "request.http", "response.http", "marker.txt")
MANIFEST_NAME = "evidence_manifest.json"


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def build_manifest(bundle_dir: str, files: list[str] | None = None) -> dict:
    """Hash the bundle's evidence files (defaults: poc-bundle/1 standard set)."""
    names = list(files) if files else [f for f in DEFAULT_FILES
                                       if os.path.isfile(os.path.join(bundle_dir, f))]
    hashes = {}
    for name in names:
        p = os.path.join(bundle_dir, name)
        if os.path.isfile(p):
            hashes[name] = sha256_file(p)
    return {
        "schema": "evidence-manifest/1",
        "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "bundle": bundle_dir,
        "files": hashes,
    }


def write_manifest(bundle_dir: str, files: list[str] | None = None) -> dict:
    manifest = build_manifest(bundle_dir, files)
    with open(os.path.join(bundle_dir, MANIFEST_NAME), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(manifest, fh, indent=2, sort_keys=True)
        fh.write("\n")
    return manifest


def verify_manifest(bundle_dir: str, manifest: dict) -> dict:
    """Re-hash and compare. Returns {ok, checked, missing, mismatched}."""
    expected = (manifest or {}).get("files") or {}
    missing, mismatched = [], []
    for name, want in expected.items():
        p = os.path.join(bundle_dir, name)
        if not os.path.isfile(p):
            missing.append(name)
        elif sha256_file(p) != want:
            mismatched.append(name)
    return {
        "ok": not missing and not mismatched and bool(expected),
        "checked": len(expected),
        "missing": missing,
        "mismatched": mismatched,
    }


def check_bundle(bundle_dir: str, manifest_name: str = MANIFEST_NAME) -> dict:
    """Verify a bundle against its sidecar manifest; available=False if none."""
    path = os.path.join(bundle_dir, manifest_name)
    if not os.path.isfile(path):
        return {"available": False, "ok": False, "checked": 0,
                "missing": [], "mismatched": []}
    try:
        with open(path, encoding="utf-8") as fh:
            manifest = json.load(fh)
    except (OSError, ValueError) as exc:
        return {"available": True, "ok": False, "checked": 0,
                "missing": [], "mismatched": [], "error": str(exc)}
    result = verify_manifest(bundle_dir, manifest)
    result["available"] = True
    return result


def main(argv: list[str] | None = None) -> int:
    for _s in (sys.stdout, sys.stderr):
        try:
            _s.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(description="Evidence integrity — sha256 manifests for PoC bundles.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    pb = sub.add_parser("build", help="hash bundle files into evidence_manifest.json")
    pb.add_argument("bundle_dir")
    pb.add_argument("--file", action="append", dest="files", help="extra file to include (repeatable)")
    pc = sub.add_parser("check", help="verify bundle against its manifest (exit 1 unless ok)")
    pc.add_argument("bundle_dir")
    pc.add_argument("--manifest", default=MANIFEST_NAME)
    args = ap.parse_args(argv)
    if args.cmd == "build":
        m = write_manifest(args.bundle_dir, args.files)
        print(json.dumps(m, indent=2, sort_keys=True))
        return 0
    result = check_bundle(args.bundle_dir, args.manifest)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
