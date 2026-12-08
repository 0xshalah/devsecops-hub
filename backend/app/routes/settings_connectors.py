import asyncio
import logging
from typing import Any, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthContext
from app.core.config import settings
from app.core.database import get_db, get_session_factory
from app.core.rbac import Permission, ensure_permission, require_any_permission, require_permission
from app.core.ssrf import SSRFBlockedError
from app.models.domain import CIConnection
from app.services.connectors_service import (
    trigger_connector_build,
    create_connector as create_connector_db,
    delete_connector as delete_connector_db,
    get_connector_or_404,
    query_connectors as query_connectors_db,
    mark_connector_synced,
    request_connector_sync,
    serialize_connector,
    test_connector_health,
    probe_connector_config,
)
from app.services.audit_service import append_audit_log
from app.services.settings_service import get_credential_cipher, utcnow
from app.services.settings_service import (
    HEALTH_TIMEOUT_SECONDS,
    SYNC_COOLDOWN_SECONDS,
    get_or_create_workspace_settings,
    patch_workspace_settings,
    reset_workspace_settings_defaults,
    serialize_workspace_settings,
)
from app.services.retention_service import run_sarif_retention_cleanup
from app.services.threat_intel_service import sync_threat_intel_feeds

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1", tags=["settings", "connectors"])

POLICY_SETTINGS_FIELDS = {
    "composite_risk_weights",
    "sla_targets_days",
    "max_risk_acceptance_days",
    "notification_routing",
}
SECURITY_SETTINGS_FIELDS = {
    "mode",
    "timezone",
    "raw_sarif_retention_days",
    "allow_private_connector_hosts",
    "webhook_signing_secret",
    "sso_enforced",
    "sso_provider",
}


class SettingsPatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["personal", "team"] | None = None
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    raw_sarif_retention_days: int | None = Field(default=None, ge=7, le=3650)
    composite_risk_weights: dict[str, float] | None = None
    sla_targets_days: dict[str, int] | None = None
    max_risk_acceptance_days: int | None = Field(default=None, ge=1, le=365)
    block_on_kev: bool | None = None
    block_on_critical_count: int | None = Field(default=None, ge=0, le=1000)
    allow_private_connector_hosts: list[str] | None = None
    notification_routing: dict[str, bool] | None = None
    webhook_signing_secret: str | None = Field(default=None, min_length=16, max_length=256)
    sso_enforced: bool | None = None
    sso_provider: Literal["github", "oidc", "saml", "google"] | None = None


class SettingsResetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sections: list[Literal["sla", "risk_weights", "retention"]] = Field(
        default_factory=lambda: ["sla", "risk_weights", "retention"], min_length=1, max_length=3
    )


class ConnectorCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: Literal["jenkins", "github", "gitlab", "sarif", "sonarqube", "snyk", "trivy", "sandbox"]
    name: str = Field(min_length=1, max_length=120)
    base_url: str = Field(min_length=1, max_length=512)
    api_token: str = Field(default="", max_length=512)
    # Jenkins only: default job the dashboard's "Run build" button should queue.
    job_name: str | None = Field(default=None, max_length=200)
    environment: Literal["local", "vps", "cloud"] = "cloud"
    priority: int = Field(default=100, ge=0, le=10000)
    is_default: bool = False
    timeout_seconds: int = Field(default=10, ge=1, le=120)


class ConnectorProbeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: Literal["jenkins", "github_actions", "github", "gitlab", "sarif", "sonarqube", "snyk", "trivy", "sandbox"]
    base_url: str = Field(min_length=1, max_length=512)
    api_token: str = Field(default="", max_length=512)
    connector_id: str | None = Field(default=None, max_length=64)
    include_jobs: bool = False
    timeout_seconds: int = Field(default=10, ge=1, le=30)


class ConnectorPatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=1, max_length=120)
    base_url: str | None = Field(default=None, min_length=1, max_length=512)
    api_token: str | None = Field(default=None, max_length=512)
    job_name: str | None = Field(default=None, max_length=200)
    environment: Literal["local", "vps", "cloud"] | None = None
    priority: int | None = Field(default=None, ge=0, le=10000)
    is_default: bool | None = None
    timeout_seconds: int | None = Field(default=None, ge=1, le=120)


class ConnectorTriggerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    job_name: str | None = Field(default=None, max_length=200)


async def _sync_threat_intel_background() -> None:
    factory = get_session_factory()
    async with factory() as session:
        try:
            await sync_threat_intel_feeds(session)
        except Exception as exc:
            await session.rollback()
            logger.warning("Background threat intel sync failed: %s", type(exc).__name__)


async def _sync_connector_metadata_background(workspace_id: str, connector_id: str) -> None:
    """Read-only metadata/artifact backfill; strictly never triggers CI builds or scans."""
    factory = get_session_factory()
    async with factory() as session:
        try:
            await mark_connector_synced(session, workspace_id, connector_id)
        except Exception as exc:
            await session.rollback()
            logger.warning("Background connector metadata sync failed: %s", type(exc).__name__)


@router.get("/settings")
async def get_settings(
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.SETTINGS_READ)),
) -> dict[str, Any]:
    row = await get_or_create_workspace_settings(db, ctx.workspace_id)
    return await serialize_workspace_settings(db, row)


@router.patch("/settings")
async def patch_settings(
    req: SettingsPatchRequest,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(
        require_any_permission(Permission.SETTINGS_WRITE_POLICY, Permission.SETTINGS_WRITE_SECURITY)
    ),
) -> dict[str, Any]:
    fields_set = set(req.model_fields_set)
    updates = req.model_dump(exclude_unset=True, exclude_none=True)
    keys = fields_set | set(updates.keys())

    if keys & POLICY_SETTINGS_FIELDS:
        ensure_permission(ctx, Permission.SETTINGS_WRITE_POLICY)
    if keys & SECURITY_SETTINGS_FIELDS:
        ensure_permission(ctx, Permission.SETTINGS_WRITE_SECURITY)

    try:
        return await patch_workspace_settings(
            db,
            workspace_id=ctx.workspace_id,
            updates=updates,
            changed_fields=keys,
            actor_id=ctx.user.id,
            actor_email=ctx.user.email,
        )
    except SSRFBlockedError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/settings/defaults")
async def reset_settings_defaults(
    req: SettingsResetRequest | None = None,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(
        require_any_permission(Permission.SETTINGS_WRITE_POLICY, Permission.SETTINGS_WRITE_SECURITY)
    ),
) -> dict[str, Any]:
    """Restore the factory values for SLA targets, risk weights, and SARIF retention."""
    sections: set[str] = set(req.sections) if req else {"sla", "risk_weights", "retention"}
    if sections & {"sla", "risk_weights"}:
        ensure_permission(ctx, Permission.SETTINGS_WRITE_POLICY)
    if "retention" in sections:
        ensure_permission(ctx, Permission.SETTINGS_WRITE_SECURITY)
    return await reset_workspace_settings_defaults(
        db,
        workspace_id=ctx.workspace_id,
        sections=sections,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
    )


@router.get("/connectors")
async def list_connectors(
    health: Literal["healthy", "degraded", "auth_error", "unreachable", "unknown"] | None = Query(default=None),
    provider: Literal["jenkins", "github", "gitlab", "sarif", "sonarqube", "snyk", "trivy", "sandbox"] | None = Query(default=None),
    q: str | None = Query(default=None, max_length=200),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.CONNECTORS_READ)),
) -> dict[str, Any]:
    return await query_connectors_db(
        db,
        ctx.workspace_id,
        health=health,
        provider=provider,
        q=q,
        page=page,
        page_size=page_size,
    )


@router.post("/connectors", status_code=201)
async def create_connector(
    req: ConnectorCreateRequest,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.CONNECTORS_WRITE)),
) -> dict[str, Any]:
    created = await create_connector_db(
        db,
        workspace_id=ctx.workspace_id,
        provider=req.provider,
        name=req.name,
        base_url=req.base_url,
        api_token=req.api_token,
        environment=req.environment,
        priority=req.priority,
        is_default=req.is_default,
        timeout_seconds=req.timeout_seconds,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
    )
    if req.job_name:
        row = await get_connector_or_404(db, ctx.workspace_id, created["id"])
        row.config_json = {**(row.config_json or {}), "job_name": req.job_name.strip()}
        row.updated_at = utcnow()
        await db.commit()
        created = serialize_connector(row)
    return created


@router.post("/connectors/probe")
async def probe_connector(
    req: ConnectorProbeRequest,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.CONNECTORS_OPERATE)),
) -> dict[str, Any]:
    provider = "github_actions" if req.provider == "github" else req.provider
    return await probe_connector_config(
        db,
        workspace_id=ctx.workspace_id,
        provider=provider,
        base_url=req.base_url,
        api_token=req.api_token,
        connector_id=req.connector_id,
        include_jobs=req.include_jobs,
        timeout_seconds=req.timeout_seconds,
    )


@router.get("/connectors/{connector_id}")
async def get_connector_detail(
    connector_id: str,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.CONNECTORS_READ)),
) -> dict[str, Any]:
    row = await get_connector_or_404(db, ctx.workspace_id, connector_id)
    return serialize_connector(row)


@router.patch("/connectors/{connector_id}")
async def update_connector(
    connector_id: str,
    req: ConnectorPatchRequest,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.CONNECTORS_WRITE)),
) -> dict[str, Any]:
    row = await get_connector_or_404(db, ctx.workspace_id, connector_id)
    if req.name is not None:
        row.display_name = req.name.strip()
    if req.base_url is not None:
        row.base_url = req.base_url.strip()
    if req.api_token is not None:
        row.credentials_ciphertext = get_credential_cipher().encrypt(
            req.api_token,
            workspace_id=ctx.workspace_id,
            connector_id=row.id,
        )
    if req.job_name is not None:
        row.config_json = {**(row.config_json or {}), "job_name": req.job_name.strip()}
    if req.environment is not None:
        row.environment = req.environment
    if req.priority is not None:
        row.priority = req.priority
    if req.timeout_seconds is not None:
        row.timeout_seconds = req.timeout_seconds
    if req.is_default is True:
        await db.execute(
            update(CIConnection)
            .where(
                CIConnection.workspace_id == ctx.workspace_id,
                CIConnection.id != row.id,
                CIConnection.is_default.is_(True),
            )
            .values(is_default=False)
        )
        row.is_default = True
    elif req.is_default is False:
        row.is_default = False
    row.updated_at = utcnow()
    append_audit_log(
        db,
        workspace_id=ctx.workspace_id,
        action="connector.updated",
        resource_type="ci_connection",
        resource_id=row.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
    )
    await db.commit()
    await db.refresh(row)
    return serialize_connector(row)


@router.post("/connectors/{connector_id}/trigger", status_code=202)
async def trigger_connector(
    connector_id: str,
    req: ConnectorTriggerRequest | None = None,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.CONNECTORS_OPERATE)),
) -> dict[str, Any]:
    return await trigger_connector_build(
        db,
        workspace_id=ctx.workspace_id,
        connector_id=connector_id,
        job_name=req.job_name if req else None,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
    )


@router.delete("/connectors/{connector_id}")
async def delete_connector(
    connector_id: str,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.RECORDS_DELETE)),
) -> dict[str, str]:
    return await delete_connector_db(
        db,
        workspace_id=ctx.workspace_id,
        connector_id=connector_id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
    )


@router.post("/settings/retention/run")
async def trigger_sarif_retention_cleanup(
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.SETTINGS_WRITE_SECURITY)),
) -> dict[str, Any]:
    return await run_sarif_retention_cleanup(
        db,
        workspace_id=ctx.workspace_id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
    )


@router.post("/threat-intel/sync", status_code=202)
async def trigger_threat_intel_sync(
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.INTEL_SYNC)),
) -> dict[str, Any]:
    if settings.is_serverless:
        try:
            await asyncio.wait_for(sync_threat_intel_feeds(db), timeout=20.0)
            return {"status": "synced", "feeds": ["first_epss", "cisa_kev"]}
        except asyncio.TimeoutError:
            await db.rollback()
            logger.warning("Inline serverless threat intel sync timed out")
            return {"status": "timeout", "feeds": ["first_epss", "cisa_kev"]}
        except Exception as exc:
            await db.rollback()
            logger.warning("Inline serverless threat intel sync failed: %s", type(exc).__name__)
            return {"status": "failed", "feeds": ["first_epss", "cisa_kev"]}
    background_tasks.add_task(_sync_threat_intel_background)
    return {"status": "queued", "feeds": ["first_epss", "cisa_kev"]}


@router.post("/connectors/{connector_id}/test")
async def test_connector(
    connector_id: str,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.CONNECTORS_OPERATE)),
) -> dict[str, Any]:
    return await test_connector_health(
        db,
        workspace_id=ctx.workspace_id,
        connector_id=connector_id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        timeout_seconds=HEALTH_TIMEOUT_SECONDS,
    )


@router.post("/connectors/{connector_id}/sync", status_code=202)
async def sync_connector(
    connector_id: str,
    background_tasks: BackgroundTasks,
    response: Response,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.CONNECTORS_OPERATE)),
) -> dict[str, Any]:
    result = await request_connector_sync(
        db,
        workspace_id=ctx.workspace_id,
        connector_id=connector_id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        cooldown_seconds=SYNC_COOLDOWN_SECONDS,
    )
    if settings.is_serverless:
        try:
            await asyncio.wait_for(mark_connector_synced(db, ctx.workspace_id, connector_id), timeout=20.0)
            result = {**result, "status": "synced"}
        except asyncio.TimeoutError:
            await db.rollback()
            logger.warning("Inline serverless connector sync timed out for %s", connector_id)
            result = {**result, "status": "timeout"}
        except Exception as exc:
            await db.rollback()
            logger.warning("Inline serverless connector sync failed: %s", type(exc).__name__)
            result = {**result, "status": "failed"}
    else:
        background_tasks.add_task(_sync_connector_metadata_background, ctx.workspace_id, connector_id)
    response.headers["Retry-After"] = str(SYNC_COOLDOWN_SECONDS)
    return result
