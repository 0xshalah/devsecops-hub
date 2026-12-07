from pathlib import Path

from app.models import domain as _domain  # noqa: F401
from app.models import notification as _notification  # noqa: F401
from app.models.domain import Base

ROOT_DIR = Path(__file__).resolve().parents[2]

# Tables without a workspace_id column must be explicitly justified in
# docs/runbooks/backup-restore.md under "Tenant-scoped restore".
NON_TENANT_TABLE_ALLOWLIST = frozenset(
    {
        "workspaces",
        "account_deletion_requests",
        "threat_intel_cache",
        "webhook_deliveries",
    }
)


def test_every_non_allowlisted_table_is_workspace_scoped():
    tables_without_ws = {
        name
        for name, table in Base.metadata.tables.items()
        if "workspace_id" not in table.columns
    }
    assert tables_without_ws == NON_TENANT_TABLE_ALLOWLIST, (
        f"Unexpected non-workspace-scoped tables: {sorted(tables_without_ws - NON_TENANT_TABLE_ALLOWLIST)} "
        f"(or stale allowlist entries: {sorted(NON_TENANT_TABLE_ALLOWLIST - tables_without_ws)})"
    )


def test_tenant_restore_scripts_exist_with_safety_guards():
    prune_sql = ROOT_DIR / "scripts" / "sql" / "tenant_prune.sql"
    verify_sql = ROOT_DIR / "scripts" / "sql" / "tenant_verify.sql"
    restore_sh = ROOT_DIR / "scripts" / "tenant_restore.sh"
    assert prune_sql.is_file()
    assert verify_sql.is_file()
    assert restore_sh.is_file()

    prune_text = prune_sql.read_text(encoding="utf-8")
    assert "session_replication_role = replica" in prune_text
    assert "session_replication_role = origin" in prune_text
    assert "auth.users" in prune_text

    restore_text = restore_sh.read_text(encoding="utf-8")
    assert "devsecops_tenant_restore_" in restore_text
    assert "tenant_restore_ok" in restore_text
