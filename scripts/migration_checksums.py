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


def update_manifest(migrations_dir: Path) -> int:
    checksums = compute_checksums(migrations_dir)
    manifest_path = migrations_dir / "checksums.json"
    manifest_path.write_text(json.dumps(checksums, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"checksums_updated count={len(checksums)} path={manifest_path}")
    return 0


def verify_manifest(migrations_dir: Path) -> int:
    manifest_path = migrations_dir / "checksums.json"
    if not manifest_path.is_file():
        print(f"checksums_failed: missing manifest {manifest_path}", file=sys.stderr)
        return 1
    recorded = json.loads(manifest_path.read_text(encoding="utf-8"))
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
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--update", action="store_true", help="Write checksums.json for all *.sql files")
    group.add_argument("--verify", action="store_true", help="Verify *.sql files against checksums.json")
    args = parser.parse_args()
    migrations_dir = Path(args.dir)
    if args.update:
        return update_manifest(migrations_dir)
    return verify_manifest(migrations_dir)


if __name__ == "__main__":
    raise SystemExit(main())
