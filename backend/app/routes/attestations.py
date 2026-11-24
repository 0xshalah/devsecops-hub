from datetime import datetime
import re
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthContext
from app.core.database import get_db
from app.core.rbac import Permission, require_permission
from app.routes.sbom import _verify_optional_ci_hmac
from app.services.attestation_service import (
    get_attestation_detail_db,
    ingest_attestation_db,
    list_attestations_db,
)

router = APIRouter(prefix="/api/v1", tags=["attestations"])
_SHA256_DIGEST_RE = re.compile(r"^sha256:[a-f0-9]{64}$")


class AttestationIngestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    service_id: str = Field(min_length=1, max_length=120)
    image_ref: str = Field(min_length=1, max_length=512)
    image_digest: str = Field(min_length=71, max_length=71)
    verification_status: Literal["verified", "failed", "unverified", "unsigned"]
    signature_type: Literal["sigstore_bundle", "keyless_fulcio", "public_key"] = "sigstore_bundle"
    bundle_media_type: str | None = Field(default=None, max_length=200)
    signer_identity: str | None = Field(default=None, max_length=512)
    oidc_issuer: str | None = Field(default=None, max_length=512)
    rekor_log_index: int | None = Field(default=None, ge=0)
    rekor_log_id: str | None = Field(default=None, max_length=256)
    predicate_types: list[str] = Field(default_factory=list, max_length=32)
    raw_verification_summary: dict[str, Any] = Field(default_factory=dict)
    verified_at: datetime | None = None
    scan_run_id: str | None = Field(default=None, max_length=64)

    @field_validator("image_digest")
    @classmethod
    def validate_image_digest(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not _SHA256_DIGEST_RE.fullmatch(cleaned):
            raise ValueError("image_digest must strictly match ^sha256:[a-f0-9]{64}$")
        return cleaned


@router.post("/ingest/attestation", status_code=201)
async def ingest_attestation(
    request: Request,
    req: AttestationIngestRequest,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.SBOM_WRITE)),
) -> dict[str, Any]:
    raw_body = await request.body()
    await _verify_optional_ci_hmac(request, db, ctx.workspace_id, raw_body)
    return await ingest_attestation_db(
        db,
        workspace_id=ctx.workspace_id,
        service_id=req.service_id,
        image_ref=req.image_ref,
        image_digest=req.image_digest,
        verification_status=req.verification_status,
        signature_type=req.signature_type,
        bundle_media_type=req.bundle_media_type,
        signer_identity=req.signer_identity,
        oidc_issuer=req.oidc_issuer,
        rekor_log_index=req.rekor_log_index,
        rekor_log_id=req.rekor_log_id,
        predicate_types=req.predicate_types,
        raw_verification_summary=req.raw_verification_summary,
        verified_at=req.verified_at,
        scan_run_id=req.scan_run_id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
    )


@router.get("/attestations")
async def list_attestations(
    service_id: str | None = Query(default=None),
    verification_status: Literal["verified", "failed", "unverified", "unsigned"] | None = Query(default=None),
    image_digest: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.SBOM_READ)),
) -> dict[str, Any]:
    return await list_attestations_db(
        db,
        ctx.workspace_id,
        service_id=service_id,
        verification_status=verification_status,
        image_digest=image_digest,
        limit=limit,
    )


@router.get("/attestations/{attestation_id}")
async def get_attestation(
    attestation_id: str,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.SBOM_READ)),
) -> dict[str, Any]:
    return await get_attestation_detail_db(db, ctx.workspace_id, attestation_id)
