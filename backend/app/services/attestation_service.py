from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import desc, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.domain import ArtifactAttestation, Service
from app.services.audit_service import append_audit_log

_SENSITIVE_KEY_TOKENS = ("private", "secret", "token", "password", "pem", "apikey", "api_key")


def sanitize_verification_summary(raw: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {}
    cleaned: dict[str, Any] = {}
    for key, val in raw.items():
        k_low = str(key).lower()
        if any(tok in k_low for tok in _SENSITIVE_KEY_TOKENS):
            continue
        if isinstance(val, dict):
            cleaned[str(key)] = sanitize_verification_summary(val)
        elif isinstance(val, list):
            cleaned[str(key)] = [
                sanitize_verification_summary(v) if isinstance(v, dict) else v
                for v in val[:50]
            ]
        elif isinstance(val, str):
            if "BEGIN PRIVATE KEY" in val or "BEGIN RSA PRIVATE KEY" in val:
                continue
            cleaned[str(key)] = val[:1000]
        else:
            cleaned[str(key)] = val
    return cleaned


async def _resolve_or_create_service(db: AsyncSession, workspace_id: str, service_ref: str) -> Service:
    ref = service_ref.strip()
    svc: Service | None = None
    try:
        UUID(ref)
        svc = (
            await db.execute(
                select(Service).where(Service.id == ref, Service.workspace_id == workspace_id)
            )
        ).scalar_one_or_none()
    except ValueError:
        pass
    if svc is None:
        svc = (
            await db.execute(
                select(Service).where(Service.workspace_id == workspace_id, Service.name == ref)
            )
        ).scalar_one_or_none()
    if svc is None:
        try:
            async with db.begin_nested():
                svc = Service(id=str(uuid4()), workspace_id=workspace_id, name=ref)
                db.add(svc)
                await db.flush()
        except IntegrityError:
            svc = (
                await db.execute(
                    select(Service).where(Service.workspace_id == workspace_id, Service.name == ref)
                )
            ).scalar_one()
    return svc


def _serialize_attestation(att: ArtifactAttestation, service_name: str) -> dict[str, Any]:
    return {
        "id": att.id,
        "workspace_id": att.workspace_id,
        "service_id": att.service_id,
        "service_name": service_name,
        "scan_run_id": att.scan_run_id,
        "image_ref": att.image_ref,
        "image_digest": att.image_digest,
        "verification_status": att.verification_status,
        "signature_type": att.signature_type,
        "bundle_media_type": att.bundle_media_type,
        "signer_identity": att.signer_identity,
        "oidc_issuer": att.oidc_issuer,
        "rekor_log_index": att.rekor_log_index,
        "rekor_log_id": att.rekor_log_id,
        "predicate_types": list(att.predicate_types or []),
        "raw_verification_summary": dict(att.raw_verification_summary or {}),
        "verified_at": att.verified_at.isoformat() if att.verified_at else None,
        "created_at": att.created_at.isoformat() if att.created_at else None,
    }


async def ingest_attestation_db(
    db: AsyncSession,
    *,
    workspace_id: str,
    service_id: str,
    image_ref: str,
    image_digest: str,
    verification_status: str,
    signature_type: str = "sigstore_bundle",
    bundle_media_type: str | None = None,
    signer_identity: str | None = None,
    oidc_issuer: str | None = None,
    rekor_log_index: int | None = None,
    rekor_log_id: str | None = None,
    predicate_types: list[str] | None = None,
    raw_verification_summary: dict[str, Any] | None = None,
    verified_at: datetime | None = None,
    scan_run_id: str | None = None,
    actor_id: str | None = None,
    actor_email: str | None = None,
) -> dict[str, Any]:
    service = await _resolve_or_create_service(db, workspace_id, service_id)
    sanitized = sanitize_verification_summary(raw_verification_summary)
    now = datetime.now(timezone.utc)
    att = ArtifactAttestation(
        id=str(uuid4()),
        workspace_id=workspace_id,
        service_id=service.id,
        scan_run_id=scan_run_id,
        image_ref=image_ref.strip(),
        image_digest=image_digest.strip().lower(),
        verification_status=verification_status,
        signature_type=signature_type,
        bundle_media_type=bundle_media_type,
        signer_identity=signer_identity,
        oidc_issuer=oidc_issuer,
        rekor_log_index=rekor_log_index,
        rekor_log_id=rekor_log_id,
        predicate_types=[str(p).strip() for p in (predicate_types or []) if str(p).strip()],
        raw_verification_summary=sanitized,
        verified_at=verified_at or (now if verification_status == "verified" else None),
    )
    db.add(att)
    append_audit_log(
        db,
        workspace_id=workspace_id,
        action="attestation.ingested",
        resource_type="artifact_attestation",
        resource_id=att.id,
        actor_id=actor_id,
        actor_email=actor_email,
        metadata={
            "service_id": service.id,
            "image_digest": att.image_digest,
            "verification_status": att.verification_status,
            "rekor_log_index": att.rekor_log_index,
        },
    )
    await db.commit()
    await db.refresh(att)
    return _serialize_attestation(att, service.name)


async def list_attestations_db(
    db: AsyncSession,
    workspace_id: str,
    *,
    service_id: str | None = None,
    verification_status: str | None = None,
    image_digest: str | None = None,
    limit: int = 100,
) -> dict[str, Any]:
    stmt = (
        select(ArtifactAttestation, Service.name)
        .join(Service, Service.id == ArtifactAttestation.service_id)
        .where(
            ArtifactAttestation.workspace_id == workspace_id,
            ArtifactAttestation.deleted_at.is_(None),
            Service.deleted_at.is_(None),
        )
        .order_by(desc(ArtifactAttestation.created_at))
        .limit(limit)
    )
    if service_id:
        stmt = stmt.where(ArtifactAttestation.service_id == service_id)
    if verification_status:
        stmt = stmt.where(ArtifactAttestation.verification_status == verification_status)
    if image_digest:
        stmt = stmt.where(ArtifactAttestation.image_digest == image_digest.strip().lower())
    rows = (await db.execute(stmt)).all()
    items = [_serialize_attestation(att, svc_name) for att, svc_name in rows]
    summary = {"total": len(items), "verified": 0, "failed": 0, "unverified": 0, "unsigned": 0}
    for item in items:
        st = item["verification_status"]
        if st in summary:
            summary[st] += 1
    return {"summary": summary, "items": items}


async def get_attestation_detail_db(
    db: AsyncSession, workspace_id: str, attestation_id: str
) -> dict[str, Any]:
    row = (
        await db.execute(
            select(ArtifactAttestation, Service.name)
            .join(Service, Service.id == ArtifactAttestation.service_id)
            .where(
                ArtifactAttestation.id == attestation_id,
                ArtifactAttestation.workspace_id == workspace_id,
                ArtifactAttestation.deleted_at.is_(None),
                Service.deleted_at.is_(None),
            )
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Attestation not found")
    att, svc_name = row
    return _serialize_attestation(att, svc_name)
