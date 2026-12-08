from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.domain import LegalHold, ScanRun
from app.services.audit_service import append_audit_log
from app.services.settings_service import get_or_create_workspace_settings, utcnow
from app.services.storage_service import StorageError, get_storage_adapter


async def run_sarif_retention_cleanup(
    db: AsyncSession,
    *,
    workspace_id: str,
    actor_id: str | None = None,
    actor_email: str | None = None,
    actor_type: str = "human",
    now: datetime | None = None,
) -> dict[str, Any]:
    current = utcnow() if now is None else now
    ws_settings = await get_or_create_workspace_settings(db, workspace_id, commit=False)
    retention_days = int(ws_settings.raw_sarif_retention_days or 90)
    cutoff = current - timedelta(days=retention_days)

    active_holds = (
        await db.execute(
            select(LegalHold).where(
                LegalHold.workspace_id == workspace_id,
                LegalHold.released_at.is_(None),
                LegalHold.resource_type.in_(["workspace", "scan_run", "service"]),
            )
        )
    ).scalars().all()
    workspace_held = any(h.resource_type == "workspace" for h in active_holds)
    held_run_ids = {str(h.resource_id) for h in active_holds if h.resource_type == "scan_run" and h.resource_id}
    held_service_ids = {str(h.resource_id) for h in active_holds if h.resource_type == "service" and h.resource_id}

    stmt = select(ScanRun).where(
        ScanRun.workspace_id == workspace_id,
        ScanRun.sarif_archive_status == "archived",
        func.coalesce(ScanRun.sarif_archived_at, ScanRun.created_at) <= cutoff,
    )
    expired_runs = (await db.execute(stmt)).scalars().all()

    adapter = get_storage_adapter()
    pruned_count = 0
    failed_count = 0
    held_skipped_count = 0
    freed_bytes = 0

    for run in expired_runs:
        if workspace_held or str(run.id) in held_run_ids or (run.service_id and str(run.service_id) in held_service_ids):
            held_skipped_count += 1
            continue
        if run.sarif_storage_bucket and run.sarif_storage_key:
            try:
                await adapter.delete_object(
                    bucket=run.sarif_storage_bucket,
                    key=run.sarif_storage_key,
                )
            except StorageError:
                failed_count += 1
                continue

        freed_bytes += int(run.sarif_size_bytes or 0)
        run.sarif_archive_status = "pruned"
        run.sarif_pruned_at = current
        run.sarif_storage_key = None
        run.updated_at = current
        pruned_count += 1

    append_audit_log(
        db,
        workspace_id=workspace_id,
        action="sarif.retention_pruned",
        resource_type="workspace_settings",
        resource_id=workspace_id,
        actor_id=actor_id,
        actor_type=actor_type,
        actor_email=actor_email,
        metadata={
            "retention_days": retention_days,
            "pruned_count": pruned_count,
            "held_skipped_count": held_skipped_count,
            "failed_count": failed_count,
            "freed_bytes": freed_bytes,
        },
    )
    await db.commit()
    return {
        "workspace_id": workspace_id,
        "retention_days": retention_days,
        "pruned_count": pruned_count,
        "held_skipped_count": held_skipped_count,
        "failed_count": failed_count,
        "freed_bytes": freed_bytes,
    }
