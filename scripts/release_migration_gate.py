#!/usr/bin/env python3
"""Fail-closed release migration gate: checksums, rollback pairs, idempotent DDL, and optional Postgres dry-run (R2)."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT_DIR = Path(__file__).resolve().parents[1]
ROLLBACK_CUTOFF = 20261205090000
IDEMPOTENCY_RULES = (
    ("CREATE TABLE", re.compile(r"\bCREATE\s+TABLE\b(?!\s+IF\s+NOT\s+EXISTS\b)", re.IGNORECASE)),
    (
        "CREATE [UNIQUE] INDEX",
        re.compile(
            r"\bCREATE\s+(?:UNIQUE\s+)?INDEX\b(?!\s+(?:CONCURRENTLY\s+)?IF\s+NOT\s+EXISTS\b)",
            re.IGNORECASE,
        ),
    ),
    ("ADD COLUMN", re.compile(r"\bADD\s+COLUMN\b(?!\s+IF\s+NOT\s+EXISTS\b)", re.IGNORECASE)),
)


def _migration_ts(filename: str) -> int:
    match = re.match(r"^(\d{14})_", filename)
    return int(match.group(1)) if match else 0


def _strip_comments(sql: str) -> str:
    return "\n".join(line for line in sql.splitlines() if not line.lstrip().startswith("--"))


def run_migration_gate(mig_dir: Path) -> tuple[bool, str]:
    checksum_script = ROOT_DIR / "scripts" / "migration_checksums.py"
    check = subprocess.run(
        [sys.executable, str(checksum_script), "--dir", str(mig_dir), "--verify"],
        capture_output=True,
        text=True,
        check=False,
    )
    if check.returncode != 0:
        return False, f"checksum_verification_failed: {(check.stderr or check.stdout).strip()}"

    sql_files = sorted(p for p in mig_dir.glob("*.sql") if p.is_file())
    if not sql_files:
        return False, "no_migrations_found"

    recent_count = 0
    for mig in sql_files:
        if _migration_ts(mig.name) < ROLLBACK_CUTOFF:
            continue
        recent_count += 1
        rollback = mig_dir / "rollback" / f"{mig.stem}.down.sql"
        if not rollback.is_file():
            return False, f"missing_rollback_file:{mig.name}"
        content = rollback.read_text(encoding="utf-8").strip()
        if not content:
            return False, f"empty_rollback_file:{rollback.name}"
        first_line = content.splitlines()[0].strip()
        if first_line != f"-- rollback-for: {mig.name}":
            return False, f"invalid_rollback_header:{rollback.name}"

        cleaned = _strip_comments(mig.read_text(encoding="utf-8"))
        for label, rx in IDEMPOTENCY_RULES:
            if rx.search(cleaned):
                return False, f"non_idempotent_ddl:{mig.name}:{label}"

    return True, f"release_migration_gate_ok total={len(sql_files)} verified_recent={recent_count}"


def main() -> int:
    parser = argparse.ArgumentParser(description="Fail-closed release migration gate")
    parser.add_argument("--dir", default="migrations", help="Migrations directory")
    parser.add_argument("--dry-run-file", default="", help="Optional migration SQL file to dry-run via migration_dry_run.sh")
    args = parser.parse_args()

    mig_dir = Path(args.dir)
    if not mig_dir.is_absolute():
        mig_dir = ROOT_DIR / mig_dir

    ok, message = run_migration_gate(mig_dir)
    if not ok:
        print(message, file=sys.stderr)
        return 1

    if args.dry_run_file:
        dry_run_script = ROOT_DIR / "scripts" / "migration_dry_run.sh"
        env = os.environ.copy()
        res = subprocess.run(
            ["bash", str(dry_run_script), args.dry_run_file],
            cwd=str(ROOT_DIR),
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        if res.returncode != 0:
            print(f"dry_run_failed: {(res.stderr or res.stdout).strip()}", file=sys.stderr)
            return 1

    print(message)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
