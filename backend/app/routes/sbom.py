import re
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthContext
from app.core.config import settings
from app.core.database import get_db
from app.core.rbac import Permission, require_permission
from app.core.webhook_auth import DeliveryDeduplicator, WebhookAuthError, verify_ci_webhook
from app.routes.webhooks import claim_webhook_delivery_db
from app.services.sbom_service import (
    SBOMPayloadTooLargeError,
    get_sbom_document_detail_db,
    ingest_sbom_document,
    list_sbom_documents_db,
    search_sbom_cross_service_db,
)
from app.services.settings_service import get_credential_cipher, get_or_create_workspace_settings

router = APIRouter(prefix="/api/v1", tags=["sbom"])
_sbom_delivery_dedup = DeliveryDeduplicator(ttl_seconds=3600)
_DIGEST_OPT_RE = re.compile(r"^(sha256:[a-f0-9]{64})?$")


class SBOMIngestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    service_id: str = Field(min_length=1, max_length=120)
    sbom: dict[str, Any]
    artifact_digest: str = Field(default="", max_length=128)
    git_sha: str = Field(default="", max_length=64)
    scan_run_id: str | None = Field(default=None, max_length=64)

    @field_validator("service_id")
    @classmethod
    def validate_service_id(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned or ".." in cleaned or "/" in cleaned or "\\" in cleaned or "\x00" in cleaned:
            raise ValueError("service_id contains disallowed path or control characters")
        return cleaned

    @field_validator("artifact_digest")
    @classmethod
    def validate_artifact_digest(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not _DIGEST_OPT_RE.fullmatch(cleaned):
            raise ValueError("artifact_digest must be empty or match sha256:<64 hex chars>")
        return cleaned


async def _verify_optional_ci_hmac(request: Request, db: AsyncSession, workspace_id: str, raw_body: bytes) -> None:
    sig = request.headers.get("x-dsh-signature")
    ts = request.headers.get("x-dsh-timestamp")
    delivery_id = request.headers.get("x-dsh-delivery-id")
    if sig is None and ts is None and delivery_id is None:
        return
    ws_settings = await get_or_create_workspace_settings(db, workspace_id, commit=False)
    secret = settings.api_token_hmac_secret.strip()
    if ws_settings.webhook_signing_secret_encrypted:
        try:
            secret = get_credential_cipher().decrypt(
                ws_settings.webhook_signing_secret_encrypted,
                workspace_id=workspace_id,
                connector_id="workspace_settings",
            )
        except Exception as exc:
            raise HTTPException(status_code=401, detail="Webhook signing secret unavailable") from exc
    if not secret:
        raise HTTPException(status_code=401, detail="Webhook signing secret is not configured")
    try:
        verify_ci_webhook(raw_body, signature=sig or "", timestamp=ts or "", secret=secret)
    except WebhookAuthError as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired webhook signature") from exc
    if delivery_id is not None:
        claimed = await claim_webhook_delivery_db(
            db,
            delivery_id=delivery_id,
            provider="ci_sbom",
            fallback_dedup=_sbom_delivery_dedup,
            ttl_seconds=3600,
        )
        if not claimed:
            raise HTTPException(status_code=409, detail="Duplicate webhook delivery ID")


@router.post("/ingest/sbom", status_code=201)
async def ingest_sbom(
    request: Request,
    req: SBOMIngestRequest,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.SBOM_WRITE)),
) -> dict[str, Any]:
    raw_body = await request.body()
    if len(raw_body) > settings.max_sbom_upload_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"SBOM payload exceeds maximum allowed size ({settings.max_sbom_upload_bytes} bytes)",
        )
    await _verify_optional_ci_hmac(request, db, ctx.workspace_id, raw_body)
    try:
        return await ingest_sbom_document(
            db,
            workspace_id=ctx.workspace_id,
            service_id=req.service_id,
            sbom=req.sbom,
            artifact_digest=req.artifact_digest,
            git_sha=req.git_sha,
            scan_run_id=req.scan_run_id,
            actor_id=ctx.user.id,
            actor_email=ctx.user.email,
        )
    except SBOMPayloadTooLargeError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/sbom/documents")
async def list_sbom_documents(
    service_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.SBOM_READ)),
) -> dict[str, Any]:
    items = await list_sbom_documents_db(db, ctx.workspace_id, service_id=service_id, limit=limit)
    return {"items": items}


@router.get("/sbom/documents/{document_id}")
async def get_sbom_document(
    document_id: str,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.SBOM_READ)),
) -> dict[str, Any]:
    return await get_sbom_document_detail_db(db, ctx.workspace_id, document_id)


@router.get("/sbom/search")
async def search_sbom(
    q: str | None = Query(default=None, max_length=200),
    ecosystem: str | None = Query(default=None, max_length=64),
    license: str | None = Query(default=None, max_length=120),
    service_id: str | None = Query(default=None, max_length=64),
    kev_only: bool = Query(default=False),
    limit: int = Query(default=100, ge=1, le=300),
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.SBOM_READ)),
) -> dict[str, Any]:
    return await search_sbom_cross_service_db(
        db,
        ctx.workspace_id,
        q=q,
        ecosystem=ecosystem,
        license_filter=license,
        service_id=service_id,
        kev_only=kev_only,
        limit=limit,
    )
