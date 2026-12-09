import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT_DIR = Path(__file__).resolve().parents[2]
MIGRATIONS_DIR = ROOT_DIR / "migrations"
ROLLBACK_CUTOFF = 20261205090000


def _normalized_sha256(path: Path) -> str:
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(raw).hexdigest()


def _migration_ts(filename: str) -> int:
    m = re.match(r"^(\d{14})_", filename)
    return int(m.group(1)) if m else 0


def _strip_sql_comments(sql: str) -> str:
    lines = [line for line in sql.splitlines() if not line.lstrip().startswith("--")]
    return "\n".join(lines)


def test_migration_checksums_match_all_sql_files():
    manifest = ROOT_DIR / "ops" / "migrations-checksums.json"
    assert manifest.is_file(), "ops/migrations-checksums.json is missing"
    assert not (MIGRATIONS_DIR / "checksums.json").exists(), (
        "migrations/ must only contain SQL files (keep checksums in ops/migrations-checksums.json)"
    )
    recorded = json.loads(manifest.read_text(encoding="utf-8"))
    sql_files = sorted(p for p in MIGRATIONS_DIR.glob("*.sql") if p.is_file())
    actual = {p.name: _normalized_sha256(p) for p in sql_files}
    assert set(recorded.keys()) == set(actual.keys()), (
        f"Checksum manifest mismatch: missing={sorted(set(actual) - set(recorded))}, "
        f"extra={sorted(set(recorded) - set(actual))}"
    )
    for name, digest in actual.items():
        assert recorded[name] == digest, f"Applied migration {name} checksum changed!"


def test_recent_migrations_have_rollback_plans_and_headers():
    sql_files = sorted(p for p in MIGRATIONS_DIR.glob("*.sql") if _migration_ts(p.name) >= ROLLBACK_CUTOFF)
    assert sql_files, "Expected at least one migration at or after rollback cutoff"
    for mig in sql_files:
        rollback = MIGRATIONS_DIR / "rollback" / f"{mig.stem}.down.sql"
        assert rollback.is_file(), f"Missing rollback file for {mig.name}: {rollback}"
        content = rollback.read_text(encoding="utf-8").strip()
        assert content, f"Rollback file is empty: {rollback}"
        first_line = content.splitlines()[0].strip()
        assert first_line == f"-- rollback-for: {mig.name}", (
            f"Rollback {rollback.name} must start with '-- rollback-for: {mig.name}', got: {first_line}"
        )


def test_recent_migrations_enforce_idempotent_ddl():
    patterns = [
        ("CREATE TABLE", re.compile(r"\bCREATE\s+TABLE\b(?!\s+IF\s+NOT\s+EXISTS\b)", re.IGNORECASE)),
        (
            "CREATE [UNIQUE] INDEX",
            re.compile(
                r"\bCREATE\s+(?:UNIQUE\s+)?INDEX\b(?!\s+(?:CONCURRENTLY\s+)?IF\s+NOT\s+EXISTS\b)",
                re.IGNORECASE,
            ),
        ),
        ("ADD COLUMN", re.compile(r"\bADD\s+COLUMN\b(?!\s+IF\s+NOT\s+EXISTS\b)", re.IGNORECASE)),
    ]
    sql_files = sorted(p for p in MIGRATIONS_DIR.glob("*.sql") if _migration_ts(p.name) >= ROLLBACK_CUTOFF)
    assert sql_files
    for mig in sql_files:
        cleaned = _strip_sql_comments(mig.read_text(encoding="utf-8"))
        for label, rx in patterns:
            assert rx.search(cleaned) is None, (
                f"Migration {mig.name} contains non-idempotent {label} without IF NOT EXISTS"
            )


def test_migration_checksum_cli_detects_tampering(tmp_path: Path):
    script = ROOT_DIR / "scripts" / "migration_checksums.py"
    assert script.is_file()
    sample = tmp_path / "20261206000000_sample.sql"
    sample.write_text("CREATE TABLE IF NOT EXISTS t (id int);\n", encoding="utf-8")

    up = subprocess.run(
        [sys.executable, str(script), "--dir", str(tmp_path), "--update"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert up.returncode == 0, up.stderr

    ok = subprocess.run(
        [sys.executable, str(script), "--dir", str(tmp_path), "--verify"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert ok.returncode == 0, ok.stderr

    sample.write_text("CREATE TABLE IF NOT EXISTS t (id bigint);\n", encoding="utf-8")
    tampered = subprocess.run(
        [sys.executable, str(script), "--dir", str(tmp_path), "--verify"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert tampered.returncode != 0
