"""G1 tests: verify complete data inventory covering every DB table, retention, legal basis, and zero secrets/PII."""

from pathlib import Path
import re

from app.models import domain as _domain  # noqa: F401
from app.models import notification as _notification  # noqa: F401
from app.models.domain import Base

ROOT_DIR = Path(__file__).resolve().parents[2]
INVENTORY_PATH = ROOT_DIR / "docs" / "compliance" / "data-inventory.md"
VALID_CLASSIFICATIONS = {"Public", "Internal", "Confidential", "Restricted-PII", "Restricted-Secret"}
SECRET_OR_PII_RE = re.compile(
    r"(dsh_(mcp|sa|scim)_[A-Za-z0-9_-]+|ghp_[A-Za-z0-9]+|eyJ[A-Za-z0-9_-]{10,}\.|[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})"
)


def _parse_inventory_rows(text: str) -> dict[str, tuple[str, str, str, str]]:
    rows: dict[str, tuple[str, str, str, str]] = {}
    for line in text.splitlines():
        if not line.startswith("| `"):
            continue
        parts = [c.strip() for c in line.strip("|").split("|")]
        if len(parts) < 5:
            continue
        table_name = parts[0].strip("`")
        owner, classification, retention, legal_basis = parts[1], parts[2], parts[3], parts[4]
        rows[table_name] = (owner, classification, retention, legal_basis)
    return rows


def test_every_model_table_is_documented_with_owner_classification_retention_and_legal_basis():
    assert INVENTORY_PATH.is_file(), f"Missing data inventory: {INVENTORY_PATH}"
    text = INVENTORY_PATH.read_text(encoding="utf-8")
    rows = _parse_inventory_rows(text)

    expected_tables = set(Base.metadata.tables.keys()) | {"auth.users", "realtime.*", "storage:sarif-archives"}
    missing = sorted(expected_tables - set(rows.keys()))
    assert not missing, f"Tables missing from docs/compliance/data-inventory.md: {missing}"

    for table_name in sorted(expected_tables):
        owner, classification, retention, legal_basis = rows[table_name]
        assert owner, f"Empty owner for {table_name}"
        assert classification in VALID_CLASSIFICATIONS, f"Invalid classification '{classification}' for {table_name}"
        assert retention and any(ch.isdigit() or kw in retention.lower() for kw in ("indefinite", "until", "life", "day", "hour", "year") for ch in retention[:1]), (
            f"Missing concrete retention for {table_name}: {retention}"
        )
        assert legal_basis, f"Empty legal basis for {table_name}"


def test_data_inventory_has_no_secrets_or_personal_pii_and_covers_per_object_retention():
    text = INVENTORY_PATH.read_text(encoding="utf-8")
    assert not SECRET_OR_PII_RE.search(text), "Data inventory must not contain secrets, JWTs, or personal emails"
    for obj in ("finding", "scan_run", "sbom", "evidence", "audit_log", "notification"):
        assert obj in text.lower(), f"Per-object retention missing '{obj}'"
