"""DSAR (GDPR/privacy) export and audited deletion with cryptographic proof certificates."""

from __future__ import annotations

import hashlib
import json
from typing import Any
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import auth_store, utcnow
from app.models.domain import (
    ApprovalRequest,
    ArtifactAttestation,
    AuditLog,
    BackgroundJob,
    CIConnection,
    Finding,
    LegalHold,
    NotificationChannel,
    PolicyGate,
    SavedView,
    SBOMDocument,
    ScanRun,
    SCIMGroup,
    SCIMUser,
    Service,
    UserMFAFactor,
    Workspace,
    WorkspaceMembership,
)
from app.models.notification import InAppNotification
from app.services.audit_service import append_audit_log
from app.services.scim_service import revoke_user_sessions


def _canonical_sha256(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


async def _assert_no_workspace_legal_hold(db: AsyncSession, workspace_id: str) -> None:
    held = (
        await db.execute(
            select(LegalHold.id).where(
                LegalHold.workspace_id == workspace_id,
                LegalHold.released_at.is_(None),
                LegalHold.resource_type == "workspace",
            )
        )
    ).scalars().first()
    if held is not None:
        raise HTTPException(status_code=409, detail="Active legal hold blocks DSAR deletion")


async def export_user_dsar(
    db: AsyncSession,
    *,
    workspace_id: str,
    subject_user_id: str,
    actor_id: str,
    actor_email: str,
) -> dict[str, Any]:
    mem = (
        await db.execute(
            select(WorkspaceMembership).where(
                WorkspaceMembership.workspace_id == workspace_id,
                WorkspaceMembership.user_id == subject_user_id,
            )
        )
    ).scalar_one_or_none()
    if mem is None:
        raise HTTPException(status_code=404, detail="Subject user not found in workspace")

    scim_rows = (
        await db.execute(
            select(SCIMUser).where(SCIMUser.workspace_id == workspace_id, SCIMUser.user_id == subject_user_id)
        )
    ).scalars().all()
    mfa_row = (
        await db.execute(
            select(UserMFAFactor).where(
                UserMFAFactor.workspace_id == workspace_id, UserMFAFactor.user_id == subject_user_id
            )
        )
    ).scalar_one_or_none()
    views = (
        await db.execute(
            select(SavedView).where(SavedView.workspace_id == workspace_id, SavedView.user_id == subject_user_id)
        )
    ).scalars().all()
    audits = (
        await db.execute(
            select(AuditLog)
            .where(AuditLog.workspace_id == workspace_id, AuditLog.actor_id == subject_user_id)
            .order_by(AuditLog.created_at.desc())
            .limit(500)
        )
    ).scalars().all()
    approvals = (
        await db.execute(
            select(ApprovalRequest).where(
                ApprovalRequest.workspace_id == workspace_id, ApprovalRequest.requested_by == subject_user_id
            )
        )
    ).scalars().all()

    data = {
        "membership": {"id": mem.id, "user_id": mem.user_id, "role": mem.role},
        "scim_profiles": [{"id": r.id, "user_name": r.user_name, "display_name": r.display_name, "active": r.active} for r in scim_rows],
        "mfa_enrolled": bool(mfa_row and mfa_row.enabled),
        "saved_views": [{"id": v.id, "name": v.name, "resource": v.resource} for v in views],
        "approvals": [{"id": a.id, "action": a.action, "status": a.status} for a in approvals],
        "audit_events": [{"id": a.id, "action": a.action, "created_at": a.created_at.isoformat() if a.created_at else None} for a in audits],
    }
    counts = {
        "memberships": 1,
        "scim_profiles": len(scim_rows),
        "saved_views": len(views),
        "approvals": len(approvals),
        "audit_events": len(audits),
    }
    now = utcnow()
    cert_id = str(uuid4())
    digest = _canonical_sha256({"certificate_id": cert_id, "workspace_id": workspace_id, "scope": "user", "subject_user_id": subject_user_id, "data": data})
    append_audit_log(
        db,
        workspace_id=workspace_id,
        action="dsar.exported",
        resource_type="dsar_export",
        resource_id=cert_id,
        actor_id=actor_id,
        actor_email=actor_email,
        metadata={"scope": "user", "subject_user_id": subject_user_id, "counts": counts, "sha256": digest},
    )
    await db.commit()
    return {
        "certificate_id": cert_id,
        "workspace_id": workspace_id,
        "scope": "user",
        "subject_user_id": subject_user_id,
        "generated_at": now.isoformat(),
        "counts": counts,
        "sha256": digest,
        "data": data,
    }


async def export_tenant_dsar(
    db: AsyncSession, *, workspace_id: str, actor_id: str, actor_email: str
) -> dict[str, Any]:
    ws = await db.get(Workspace, workspace_id)
    if ws is None:
        raise HTTPException(status_code=404, detail="Workspace not found")
    members = (await db.execute(select(WorkspaceMembership).where(WorkspaceMembership.workspace_id == workspace_id))).scalars().all()
    services = (await db.execute(select(Service).where(Service.workspace_id == workspace_id))).scalars().all()
    findings = (await db.execute(select(Finding).where(Finding.workspace_id == workspace_id).limit(2000))).scalars().all()
    runs = (await db.execute(select(ScanRun).where(ScanRun.workspace_id == workspace_id).limit(1000))).scalars().all()
    sboms = (await db.execute(select(SBOMDocument).where(SBOMDocument.workspace_id == workspace_id).limit(500))).scalars().all()
    holds = (await db.execute(select(LegalHold).where(LegalHold.workspace_id == workspace_id))).scalars().all()
    audits = (await db.execute(select(AuditLog).where(AuditLog.workspace_id == workspace_id).order_by(AuditLog.created_at.desc()).limit(1000))).scalars().all()

    data = {
        "workspace": {"id": ws.id, "name": ws.name, "slug": ws.slug, "mode": ws.mode},
        "members": [{"id": m.id, "user_id": m.user_id, "role": m.role} for m in members],
        "services": [{"id": s.id, "name": s.name, "exposure": s.exposure} for s in services],
        "findings": [{"id": f.id, "title": f.title, "severity": f.severity, "triage_status": f.triage_status} for f in findings],
        "scan_runs": [{"id": r.id, "provider": r.provider, "status": r.status} for r in runs],
        "sbom_documents": [{"id": d.id, "format": d.format, "component_count": d.component_count} for d in sboms],
        "legal_holds": [{"id": h.id, "resource_type": h.resource_type, "released_at": h.released_at.isoformat() if h.released_at else None} for h in holds],
        "audit_events": [{"id": a.id, "action": a.action, "created_at": a.created_at.isoformat() if a.created_at else None} for a in audits],
    }
    counts = {k: len(v) for k, v in data.items() if isinstance(v, list)}
    now = utcnow()
    cert_id = str(uuid4())
    digest = _canonical_sha256({"certificate_id": cert_id, "workspace_id": workspace_id, "scope": "tenant", "data": data})
    append_audit_log(
        db,
        workspace_id=workspace_id,
        action="dsar.exported",
        resource_type="dsar_export",
        resource_id=cert_id,
        actor_id=actor_id,
        actor_email=actor_email,
        metadata={"scope": "tenant", "counts": counts, "sha256": digest},
    )
    await db.commit()
    return {
        "certificate_id": cert_id,
        "workspace_id": workspace_id,
        "scope": "tenant",
        "subject_user_id": None,
        "generated_at": now.isoformat(),
        "counts": counts,
        "sha256": digest,
        "data": data,
    }


async def delete_user_dsar(
    db: AsyncSession,
    *,
    workspace_id: str,
    subject_user_id: str,
    reason: str,
    actor_id: str,
    actor_email: str,
) -> dict[str, Any]:
    await _assert_no_workspace_legal_hold(db, workspace_id)
    mem = (
        await db.execute(
            select(WorkspaceMembership).where(
                WorkspaceMembership.workspace_id == workspace_id,
                WorkspaceMembership.user_id == subject_user_id,
            )
        )
    ).scalar_one_or_none()
    if mem is None:
        raise HTTPException(status_code=404, detail="Subject user not found in workspace")
    if mem.role == "owner":
        owners = int(
            (
                await db.execute(
                    select(func.count(WorkspaceMembership.id)).where(
                        WorkspaceMembership.workspace_id == workspace_id, WorkspaceMembership.role == "owner"
                    )
                )
            ).scalar_one()
            or 0
        )
        if owners <= 1:
            raise HTTPException(status_code=409, detail="Transfer ownership before deleting the sole owner")

    mfa_del = (
        await db.execute(
            delete(UserMFAFactor).where(
                UserMFAFactor.workspace_id == workspace_id, UserMFAFactor.user_id == subject_user_id
            )
        )
    ).rowcount or 0
    scim_del = (
        await db.execute(
            delete(SCIMUser).where(SCIMUser.workspace_id == workspace_id, SCIMUser.user_id == subject_user_id)
        )
    ).rowcount or 0
    views_del = (
        await db.execute(
            delete(SavedView).where(SavedView.workspace_id == workspace_id, SavedView.user_id == subject_user_id)
        )
    ).rowcount or 0
    await db.delete(mem)
    auth_store.memberships.pop((subject_user_id, workspace_id), None)
    revoked_sessions = revoke_user_sessions(subject_user_id)

    # Anonymize subject PII in audit logs while preserving immutable audit trail
    anon_hash = hashlib.sha256(subject_user_id.encode("utf-8")).hexdigest()[:12]
    anon_email = f"redacted-{anon_hash}@erased.invalid"
    audit_rows = (
        await db.execute(
            select(AuditLog).where(AuditLog.workspace_id == workspace_id, AuditLog.actor_id == subject_user_id)
        )
    ).scalars().all()
    for row in audit_rows:
        row.actor_email = anon_email

    deleted_counts = {
        "memberships": 1,
        "mfa_factors": int(mfa_del),
        "scim_users": int(scim_del),
        "saved_views": int(views_del),
        "revoked_sessions": int(revoked_sessions),
        "audit_logs_anonymized": len(audit_rows),
    }
    now = utcnow()
    cert_id = str(uuid4())
    cert_sha = _canonical_sha256(
        {
            "certificate_id": cert_id,
            "workspace_id": workspace_id,
            "scope": "user",
            "subject_user_id": subject_user_id,
            "deleted_counts": deleted_counts,
            "executed_at": now.isoformat(),
            "actor_id": actor_id,
        }
    )
    audit = append_audit_log(
        db,
        workspace_id=workspace_id,
        action="dsar.deleted",
        resource_type="dsar_deletion_certificate",
        resource_id=cert_id,
        actor_id=actor_id,
        actor_email=actor_email,
        reason=reason,
        metadata={
            "scope": "user",
            "subject_user_id": subject_user_id,
            "deleted_counts": deleted_counts,
            "certificate_sha256": cert_sha,
        },
    )
    await db.commit()
    return {
        "certificate_id": cert_id,
        "workspace_id": workspace_id,
        "scope": "user",
        "subject_user_id": subject_user_id,
        "executed_at": now.isoformat(),
        "deleted_counts": deleted_counts,
        "certificate_sha256": cert_sha,
        "audit_log_id": audit.id,
    }


async def delete_tenant_dsar(
    db: AsyncSession,
    *,
    workspace_id: str,
    confirm_workspace_slug: str | None,
    reason: str,
    actor_id: str,
    actor_email: str,
) -> dict[str, Any]:
    await _assert_no_workspace_legal_hold(db, workspace_id)
    ws = await db.get(Workspace, workspace_id)
    if ws is None:
        raise HTTPException(status_code=404, detail="Workspace not found")
    if (confirm_workspace_slug or "").strip() != ws.slug:
        raise HTTPException(status_code=409, detail="confirm_workspace_slug must match workspace slug")

    targets: list[tuple[str, Any]] = [
        ("findings", Finding),
        ("scan_runs", ScanRun),
        ("sbom_documents", SBOMDocument),
        ("artifact_attestations", ArtifactAttestation),
        ("policy_gates", PolicyGate),
        ("services", Service),
        ("ci_connections", CIConnection),
        ("notification_channels", NotificationChannel),
        ("in_app_notifications", InAppNotification),
        ("saved_views", SavedView),
        ("background_jobs", BackgroundJob),
        ("scim_users", SCIMUser),
        ("scim_groups", SCIMGroup),
    ]
    deleted_counts: dict[str, int] = {}
    for key, model in targets:
        res = await db.execute(delete(model).where(model.workspace_id == workspace_id))
        deleted_counts[key] = int(res.rowcount or 0)

    now = utcnow()
    cert_id = str(uuid4())
    cert_sha = _canonical_sha256(
        {
            "certificate_id": cert_id,
            "workspace_id": workspace_id,
            "scope": "tenant",
            "deleted_counts": deleted_counts,
            "executed_at": now.isoformat(),
            "actor_id": actor_id,
        }
    )
    audit = append_audit_log(
        db,
        workspace_id=workspace_id,
        action="dsar.deleted",
        resource_type="dsar_deletion_certificate",
        resource_id=cert_id,
        actor_id=actor_id,
        actor_email=actor_email,
        reason=reason,
        metadata={"scope": "tenant", "deleted_counts": deleted_counts, "certificate_sha256": cert_sha},
    )
    await db.commit()
    return {
        "certificate_id": cert_id,
        "workspace_id": workspace_id,
        "scope": "tenant",
        "subject_user_id": None,
        "executed_at": now.isoformat(),
        "deleted_counts": deleted_counts,
        "certificate_sha256": cert_sha,
        "audit_log_id": audit.id,
    }
