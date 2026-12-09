#!/usr/bin/env python3
"""Generate or verify CRLF-normalized SHA-256 checksums for SQL migrations.

Usage:
  python scripts/migration_checksums.py --update
  python scripts/migration_checksums.py --verify
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys


def compute_checksums(migrations_dir: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for sql_file in sorted(migrations_dir.glob("*.sql")):
        if not sql_file.is_file():
            continue
        normalized = sql_file.read_bytes().replace(b"\r\n", b"\n")
        out[sql_file.name] = hashlib.sha256(normalized).hexdigest()
    return out


def _default_manifest_path(migrations_dir: Path) -> Path:
    if migrations_dir.name == "migrations" and (migrations_dir.parent / "ops").is_dir():
        return migrations_dir.parent / "ops" / "migrations-checksums.json"
    return migrations_dir / "checksums.json"


def update_manifest(migrations_dir: Path, manifest_path: Path | None = None) -> int:
    checksums = compute_checksums(migrations_dir)
    target = manifest_path or _default_manifest_path(migrations_dir)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(checksums, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"checksums_updated count={len(checksums)} path={target}")
    return 0


def verify_manifest(migrations_dir: Path, manifest_path: Path | None = None) -> int:
    target = manifest_path or _default_manifest_path(migrations_dir)
    if not target.is_file():
        print(f"checksums_failed: missing manifest {target}", file=sys.stderr)
        return 1
    recorded = json.loads(target.read_text(encoding="utf-8"))
    actual = compute_checksums(migrations_dir)
    errors: list[str] = []
    for name in sorted(set(actual) - set(recorded)):
        errors.append(f"untracked migration: {name}")
    for name in sorted(set(recorded) - set(actual)):
        errors.append(f"missing migration file: {name}")
    for name in sorted(set(actual) & set(recorded)):
        if actual[name] != recorded[name]:
            errors.append(f"checksum mismatch for {name}: expected {recorded[name]} got {actual[name]}")
    if errors:
        for err in errors:
            print(f"checksums_failed: {err}", file=sys.stderr)
        return 1
    print(f"checksums_ok count={len(actual)}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Migration SQL checksum tool (CRLF-normalized SHA-256).")
    parser.add_argument("--dir", default="migrations", help="Migrations directory (default: migrations)")
    parser.add_argument("--manifest", default="", help="Optional checksum manifest path")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--update", action="store_true", help="Write checksum manifest for all *.sql files")
    group.add_argument("--verify", action="store_true", help="Verify *.sql files against checksum manifest")
    args = parser.parse_args()
    migrations_dir = Path(args.dir)
    manifest_path = Path(args.manifest) if args.manifest else None
    if args.update:
        return update_manifest(migrations_dir, manifest_path)
    return verify_manifest(migrations_dir, manifest_path)


if __name__ == "__main__":
    raise SystemExit(main())
