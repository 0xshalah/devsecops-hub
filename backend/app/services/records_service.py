"""Archive, restore, and purge user content.

Nothing here hard-deletes on the first click. Archived rows leave the active lists, stay queryable in
Trash for 30 days, and can be restored. Purge is owner-only and refuses rows still inside the grace
window unless `force` is explicit. Audit logs are intentionally not part of this registry.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.domain import (
    ArtifactAttestation,
    CIConnection,
    Finding,
    LegalHold,
    NotificationChannel,
    PolicyGate,
    SavedView,
    SBOMDocument,
    ScanRun,
    Service,
    ServiceCITarget,
    Workspace,
)
from app.services.audit_service import append_audit_log
from app.services.settings_service import utcnow

GRACE_DAYS = 30


@dataclass(frozen=True)
class RecordType:
    model: type
    label_attr: str
    resource_type: str
    purge_blocker: str | None = None


RECORD_TYPES: dict[str, RecordType] = {
    "service": RecordType(Service, "name", "service"),
    "finding": RecordType(Finding, "title", "finding"),
    "scan_run": RecordType(ScanRun, "provider", "scan_run"),
    "connector": RecordType(CIConnection, "display_name", "ci_connection"),
    "policy": RecordType(PolicyGate, "name", "policy_gate"),
    "sbom": RecordType(SBOMDocument, "artifact_digest", "sbom_document"),
    "attestation": RecordType(ArtifactAttestation, "image_ref", "artifact_attestation"),
    "notifier": RecordType(NotificationChannel, "name", "notification_channel"),
    "view": RecordType(SavedView, "name", "saved_view"),
}
TYPE_ALIASES = {"scan-run": "scan_run", "scanrun": "scan_run"}


def resolve_type(name: str) -> RecordType:
    key = TYPE_ALIASES.get(name, name)
    if key not in RECORD_TYPES:
        raise ValueError(f"Unknown record type: {name}")
    return RECORD_TYPES[key]


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _label(row: Any, spec: RecordType) -> str:
    value = getattr(row, spec.label_attr, None)
    return str(value or row.id)


def _serialize(row: Any, spec: RecordType) -> dict[str, Any]:
    deleted_at = _aware(row.deleted_at)
    return {
        "type": next(key for key, value in RECORD_TYPES.items() if value is spec),
        "id": row.id,
        "name": _label(row, spec),
        "workspace_id": row.workspace_id,
        "deleted_at": deleted_at.isoformat() if deleted_at else None,
        "purge_after": (deleted_at + timedelta(days=GRACE_DAYS)).isoformat() if deleted_at else None,
        "deleted_by": row.deleted_by,
        "reason": row.delete_reason,
    }


async def archive_records(
    db: AsyncSession,
    *,
    workspace_id: str,
    record_type: str,
    ids: list[str],
    actor_id: str | None,
    actor_email: str | None,
    reason: str | None,
    commit: bool = True,
) -> dict[str, Any]:
    spec = resolve_type(record_type)
    rows = (
        await db.execute(
            select(spec.model).where(
                spec.model.workspace_id == workspace_id,
                spec.model.id.in_(ids),
            )
        )
    ).scalars().all()
    now = utcnow()
    archived: list[str] = []
    skipped: list[str] = []
    for row in rows:
        if row.deleted_at is not None:
            skipped.append(row.id)
            continue
        row.deleted_at = now
        row.deleted_by = actor_id
        row.delete_reason = (reason or "").strip()[:500] or None
        archived.append(row.id)
        append_audit_log(
            db,
            workspace_id=workspace_id,
            action="record.archived",
            resource_type=spec.resource_type,
            resource_id=row.id,
            actor_id=actor_id,
            actor_email=actor_email,
            metadata={
                "record_type": record_type,
                "label": _label(row, spec),
                "reason": row.delete_reason,
            },
        )
    if commit:
        await db.commit()
    missing = sorted(set(ids) - {row.id for row in rows})
    return {"archived": archived, "skipped": skipped, "missing": missing, "count": len(archived)}


async def restore_records(
    db: AsyncSession,
    *,
    workspace_id: str,
    record_type: str,
    ids: list[str],
    actor_id: str | None,
    actor_email: str | None,
) -> dict[str, Any]:
    spec = resolve_type(record_type)
    rows = (
        await db.execute(
            select(spec.model).where(
                spec.model.workspace_id == workspace_id,
                spec.model.id.in_(ids),
                spec.model.deleted_at.is_not(None),
            )
        )
    ).scalars().all()
    restored: list[str] = []
    for row in rows:
        row.deleted_at = None
        row.deleted_by = None
        row.delete_reason = None
        restored.append(row.id)
        append_audit_log(
            db,
            workspace_id=workspace_id,
            action="record.restored",
            resource_type=spec.resource_type,
            resource_id=row.id,
            actor_id=actor_id,
            actor_email=actor_email,
            metadata={"record_type": record_type, "label": _label(row, spec)},
        )
    await db.commit()
    missing = sorted(set(ids) - {row.id for row in rows})
    return {"restored": restored, "missing": missing, "count": len(restored)}


async def purge_records(
    db: AsyncSession,
    *,
    workspace_id: str,
    record_type: str,
    ids: list[str],
    actor_id: str | None,
    actor_email: str | None,
    force: bool,
) -> dict[str, Any]:
    spec = resolve_type(record_type)
    hold_rows = (
        await db.execute(
            select(LegalHold).where(
                LegalHold.workspace_id == workspace_id,
                LegalHold.released_at.is_(None),
                LegalHold.resource_type.in_(["workspace", record_type]),
                (LegalHold.resource_id.is_(None)) | (LegalHold.resource_id.in_(ids)),
            )
        )
    ).scalars().all()
    if hold_rows:
        raise HTTPException(
            status_code=409,
            detail=f"Legal hold blocks purge for {record_type}; release the hold first",
        )
    rows = (
        await db.execute(
            select(spec.model).where(
                spec.model.workspace_id == workspace_id,
                spec.model.id.in_(ids),
                spec.model.deleted_at.is_not(None),
            )
        )
    ).scalars().all()
    now = utcnow()
    cutoff = now - timedelta(days=GRACE_DAYS)
    purged: list[str] = []
    too_young: list[str] = []
    for row in rows:
        deleted_at = _aware(row.deleted_at)
        if not force and deleted_at is not None and deleted_at > cutoff:
            too_young.append(row.id)
            continue
        purged.append(row.id)
        append_audit_log(
            db,
            workspace_id=workspace_id,
            action="record.purged",
            resource_type=spec.resource_type,
            resource_id=row.id,
            actor_id=actor_id,
            actor_email=actor_email,
            metadata={
                "record_type": record_type,
                "label": _label(row, spec),
                "force": force,
            },
        )
        await db.delete(row)
    await db.commit()
    return {
        "purged": purged,
        "too_young": too_young,
        "count": len(purged),
        "grace_days": GRACE_DAYS,
    }


async def deletion_impact(db: AsyncSession, *, workspace_id: str, service_id: str) -> dict[str, int]:
    async def count(model, *where) -> int:
        return int(
            (
                await db.execute(
                    select(func.count()).select_from(model).where(*where)
                )
            ).scalar()
            or 0
        )

    return {
        "findings": await count(Finding, Finding.workspace_id == workspace_id, Finding.service_id == service_id),
        "scan_runs": await count(ScanRun, ScanRun.workspace_id == workspace_id, ScanRun.service_id == service_id),
        "sbom_documents": await count(SBOMDocument, SBOMDocument.workspace_id == workspace_id, SBOMDocument.service_id == service_id),
        "attestations": await count(ArtifactAttestation, ArtifactAttestation.workspace_id == workspace_id, ArtifactAttestation.service_id == service_id),
        "ci_targets": await count(ServiceCITarget, ServiceCITarget.workspace_id == workspace_id, ServiceCITarget.service_id == service_id),
    }


async def trash_snapshot(db: AsyncSession, *, workspace_id: str) -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    counts: dict[str, int] = {}
    for key, spec in RECORD_TYPES.items():
        rows = (
            await db.execute(
                select(spec.model)
                .where(spec.model.workspace_id == workspace_id, spec.model.deleted_at.is_not(None))
                .order_by(spec.model.deleted_at.desc())
            )
        ).scalars().all()
        counts[key] = len(rows)
        items.extend(_serialize(row, spec) for row in rows)
    items.sort(key=lambda item: item["deleted_at"] or "", reverse=True)
    workspaces = (
        await db.execute(
            select(Workspace).where(
                Workspace.id == workspace_id, Workspace.deleted_at.is_not(None)
            )
        )
    ).scalars().all()
    counts["workspace"] = len(workspaces)
    return {"items": items, "counts": counts, "total": sum(counts.values())}


async def purge_expired(db: AsyncSession, *, workspace_id: str) -> dict[str, int]:
    cutoff = utcnow() - timedelta(days=GRACE_DAYS)
    purged: dict[str, int] = {}
    workspace_hold = (
        await db.execute(
            select(LegalHold.id).where(
                LegalHold.workspace_id == workspace_id,
                LegalHold.released_at.is_(None),
                LegalHold.resource_type == "workspace",
            )
        )
    ).scalars().first()
    if workspace_hold is not None:
        return {key: 0 for key in RECORD_TYPES}
    for key, spec in RECORD_TYPES.items():
        held_ids = set(
            (
                await db.execute(
                    select(LegalHold.resource_id).where(
                        LegalHold.workspace_id == workspace_id,
                        LegalHold.released_at.is_(None),
                        LegalHold.resource_type == key,
                        LegalHold.resource_id.is_not(None),
                    )
                )
            ).scalars().all()
        )
        rows = (
            await db.execute(
                select(spec.model).where(
                    spec.model.workspace_id == workspace_id,
                    spec.model.deleted_at.is_not(None),
                    spec.model.deleted_at <= cutoff,
                )
            )
        ).scalars().all()
        for row in rows:
            if row.id in held_ids:
                continue
            await db.delete(row)
        purged[key] = len([row for row in rows if row.id not in held_ids])
    await db.commit()
    return purged
