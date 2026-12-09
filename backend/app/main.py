from contextlib import asynccontextmanager
import asyncio
import hmac
import logging
import os
import re
import time
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthContext
from app.core.config import settings
from app.core.database import check_db_health, dispose_engine, get_db, get_engine
from app.core.metrics import cron_run, record_backup_gauges, record_pool_gauges, render_metrics, set_gauge
from app.core.request_context import LOG_CTX_KEY, configure_access_logging, observe_request, resolve_request_id
from app.core.tracing import install_db_tracing
from app.core.rbac import Permission, require_permission
from app.core.webhook_auth import DeliveryDeduplicator, WebhookAuthError, verify_ci_webhook
from app.routes.attestations import router as attestations_router
from app.routes.account import router as account_router
from app.routes.auth import router as auth_router
from app.routes.ci import router as ci_router
from app.routes.ci_builds import router as ci_builds_router
from app.routes.connector_ops import router as connector_ops_router
from app.routes.config_portability import router as config_router
from app.routes.dsar import router as dsar_router
from app.routes.automation import router as automation_router
from app.routes.evidence import router as evidence_router
from app.routes.feature_flags import router as feature_flags_router
from app.routes.findings import router as findings_router
from app.routes.governance import router as governance_router
from app.routes.jobs import router as jobs_router
from app.routes.mcp_tokens import router as mcp_tokens_router
from app.routes.mfa import router as mfa_router
from app.routes.metrics import router as metrics_router
from app.routes.notifications import router as notifications_router
from app.routes.realtime import router as realtime_router
from app.routes.views import router as views_router
from app.routes.notifiers import router as notifiers_router
from app.routes.observability import router as observability_router
from app.routes.platform import router as platform_router
from app.routes.profile import router as profile_router
from app.routes.records import router as records_router
from app.routes.release_ops import router as release_ops_router
from app.routes.roles import router as roles_router
from app.routes.sbom import router as sbom_router
from app.routes.scim import router as scim_router
from app.routes.services import router as services_router
from app.routes.service_accounts import router as service_accounts_router
from app.routes.settings_connectors import router as settings_connectors_router
from app.routes.webhook_deliveries import router as webhook_deliveries_router
from app.routes.webhooks import claim_webhook_delivery_db, router as webhooks_router
from app.routes.workspaces import router as workspaces_router
from app.models.domain import Workspace
from app.services.entitlement_service import enforce_finding_quota
from app.services.ingest_service import ingest_sarif_run
from app.services.job_queue_service import refresh_queue_metrics
from app.services.jenkins_health import jenkins_health_loop, probe_interval
from app.services.jenkins_monitor import jenkins_build_monitor_loop
from app.services.realtime_hub import realtime_hub
from app.services.retention_service import run_sarif_retention_cleanup
from app.services.settings_service import get_credential_cipher, get_or_create_workspace_settings
from app.services.storage_service import SarifPayloadTooLargeError, validate_storage_provider

logger = logging.getLogger(__name__)
configure_access_logging()
install_db_tracing()
_SAFE_SCANNER_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}$")
_ci_delivery_dedup = DeliveryDeduplicator(ttl_seconds=3600)
_APP_STARTED_AT = time.time()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    validate_storage_provider()
    health_task: asyncio.Task[None] | None = None
    build_monitor_task: asyncio.Task[None] | None = None
    realtime_task: asyncio.Task[None] | None = None
    if probe_interval() > 0:
        health_task = asyncio.create_task(jenkins_health_loop(probe_interval()))
    if settings.ci_build_poll_interval_seconds > 0 and not os.getenv("PYTEST_CURRENT_TEST"):
        build_monitor_task = asyncio.create_task(jenkins_build_monitor_loop())
    if not os.getenv("PYTEST_CURRENT_TEST"):
        realtime_task = asyncio.create_task(realtime_hub.run_listener_loop())
    yield
    for task in (health_task, build_monitor_task, realtime_task):
        if task is not None:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
    await dispose_engine()


app = FastAPI(title=settings.app_name, version="0.2.0", lifespan=lifespan)
app.include_router(auth_router)
app.include_router(profile_router)
app.include_router(connector_ops_router)
app.include_router(settings_connectors_router)
app.include_router(ci_router)
app.include_router(ci_builds_router)
app.include_router(findings_router)
app.include_router(metrics_router)
app.include_router(governance_router)
app.include_router(jobs_router)
app.include_router(sbom_router)
app.include_router(scim_router)
app.include_router(services_router)
app.include_router(service_accounts_router)
app.include_router(attestations_router)
app.include_router(evidence_router)
app.include_router(mcp_tokens_router)
app.include_router(mfa_router)
app.include_router(notifications_router)
app.include_router(realtime_router)
app.include_router(views_router)
app.include_router(notifiers_router)
app.include_router(observability_router)
app.include_router(platform_router)
app.include_router(release_ops_router)
app.include_router(feature_flags_router)
app.include_router(records_router)
app.include_router(roles_router)
app.include_router(webhook_deliveries_router)
app.include_router(webhooks_router)
app.include_router(workspaces_router)
app.include_router(account_router)
app.include_router(config_router)
app.include_router(dsar_router)
app.include_router(automation_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def server_timing_middleware(request: Request, call_next):
    return await observe_request(request, call_next)


@app.exception_handler(Exception)
async def global_unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    log_ctx = request.scope.get(LOG_CTX_KEY)
    request_id = log_ctx.get("request_id") if isinstance(log_ctx, dict) and log_ctx.get("request_id") else resolve_request_id(request)
    logger.error(
        "Unhandled server exception [request_id=%s method=%s path=%s type=%s]",
        request_id,
        request.method,
        request.url.path,
        type(exc).__name__,
        exc_info=True,
    )
    headers = {"X-Request-ID": request_id}
    if isinstance(log_ctx, dict) and log_ctx.get("traceparent"):
        headers["traceparent"] = str(log_ctx["traceparent"])
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error", "request_id": request_id},
        headers=headers,
    )


class SarifIngestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # CI pipelines send the repository/service *name* here. `service_name` is the honest field
    # name; `service_id` stays accepted (deprecated) so existing pipelines keep working.
    service_name: str = Field(
        min_length=1,
        max_length=120,
        validation_alias=AliasChoices("service_name", "service_id"),
    )
    exposure: str = Field(default="internal_prod")
    sarif: dict[str, Any]
    ci_connection_id: str | None = Field(default=None, max_length=64)
    external_run_id: str | None = Field(default=None, max_length=128)
    git_sha: str = Field(default="", max_length=64)
    branch: str = Field(default="main", max_length=128)
    scanner_name: str = Field(default="sarif", max_length=64)
    epss_overrides: dict[str, float] = Field(default_factory=dict)
    kev_cves: list[str] = Field(default_factory=list)

    @field_validator("scanner_name")
    @classmethod
    def validate_scanner_name(cls, value: str) -> str:
        cleaned = value.strip()
        if (
            not cleaned
            or ".." in cleaned
            or "/" in cleaned
            or "\\" in cleaned
            or "\x00" in cleaned
            or not _SAFE_SCANNER_RE.fullmatch(cleaned)
        ):
            raise ValueError("scanner_name contains disallowed path or control characters")
        return cleaned


@app.get("/metrics", include_in_schema=False)
async def metrics_endpoint(request: Request, db: AsyncSession = Depends(get_db)) -> PlainTextResponse:
    expected = settings.metrics_token.strip()
    if expected:
        provided = request.headers.get("authorization", "").strip()
        if not provided.lower().startswith("bearer ") or not hmac.compare_digest(
            provided[7:].strip(), expected
        ):
            raise HTTPException(status_code=401, detail="Unauthorized metrics request")
    db_ok = await check_db_health(db)
    set_gauge("db_up", 1 if db_ok else 0)
    record_pool_gauges(get_engine().pool)
    if db_ok:
        try:
            await refresh_queue_metrics(db)
        except Exception:
            logger.debug("Queue metrics refresh skipped during /metrics scrape", exc_info=True)
    if settings.backup_status_file.strip():
        record_backup_gauges(settings.backup_status_file.strip())
    return PlainTextResponse(render_metrics(), media_type="text/plain; version=0.0.4")


@app.get("/health")
@app.get("/api/v1/health/live")
async def health_live() -> dict[str, str]:
    return {"status": "ok", "service": settings.app_name}


@app.get("/api/v1/health")
@app.get("/api/v1/health/ready")
async def health_ready(db: AsyncSession = Depends(get_db)) -> dict[str, str]:
    ok = await check_db_health(db)
    if not ok:
        raise HTTPException(
            status_code=503,
            detail="Database connectivity check failed",
        )
    return {"status": "ok", "service": settings.app_name, "database": "connected"}


@app.get("/api/v1/status")
async def status_endpoint(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    db_ok = await check_db_health(db)
    return {
        "status": "degraded" if not db_ok else "ok",
        "service": settings.app_name,
        "version": app.version,
        "uptime_seconds": round(time.time() - _APP_STARTED_AT, 2),
        "maintenance": bool(settings.maintenance_mode),
        "components": {"database": "up" if db_ok else "down"},
    }


@app.get("/api/v1/cron/retention")
async def cron_sarif_retention(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    expected = settings.cron_secret.strip()
    auth_header = request.headers.get("authorization", "").strip()
    provided = auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else ""
    if not expected or not provided or not hmac.compare_digest(provided, expected):
        raise HTTPException(status_code=401, detail="Unauthorized cron request")

    with cron_run("retention"):
        ws_ids = list((await db.execute(select(Workspace.id))).scalars().all())
        results: list[dict[str, Any]] = []
        for ws_id in ws_ids:
            summary = await run_sarif_retention_cleanup(
                db,
                workspace_id=str(ws_id),
                actor_id="vercel-cron",
                actor_email="cron@system.local",
                actor_type="system",
            )
            results.append(summary)
    return {"status": "ok", "workspaces_processed": len(results), "results": results}


async def _resolve_webhook_secret(db: AsyncSession, workspace_id: str) -> str:
    ws_settings = await get_or_create_workspace_settings(db, workspace_id, commit=False)
    if ws_settings.webhook_signing_secret_encrypted:
        try:
            return get_credential_cipher().decrypt(
                ws_settings.webhook_signing_secret_encrypted,
                workspace_id=workspace_id,
                connector_id="workspace_settings",
            )
        except Exception as exc:
            raise HTTPException(status_code=401, detail="Webhook signing secret unavailable") from exc
    return settings.api_token_hmac_secret.strip()


@app.post("/api/v1/ingest/sarif")
async def ingest_sarif(
    request: Request,
    req: SarifIngestRequest,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.SCANS_TRIGGER)),
) -> dict[str, Any]:
    raw_body = await request.body()
    if len(raw_body) > settings.max_sarif_upload_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"SARIF payload exceeds maximum allowed size ({settings.max_sarif_upload_bytes} bytes)",
        )
    await enforce_finding_quota(db, ctx.workspace_id)

    sig_header = request.headers.get("x-dsh-signature")
    ts_header = request.headers.get("x-dsh-timestamp")
    delivery_id = request.headers.get("x-dsh-delivery-id")
    if sig_header is not None or ts_header is not None or delivery_id is not None:
        secret = await _resolve_webhook_secret(db, ctx.workspace_id)
        if not secret:
            raise HTTPException(status_code=401, detail="Webhook signing secret is not configured")
        try:
            verify_ci_webhook(
                raw_body,
                signature=sig_header or "",
                timestamp=ts_header or "",
                secret=secret,
            )
        except WebhookAuthError as exc:
            raise HTTPException(status_code=401, detail="Invalid or expired webhook signature") from exc
        if delivery_id is not None:
            claimed = await claim_webhook_delivery_db(
                db,
                delivery_id=delivery_id,
                provider="ci_sarif",
                fallback_dedup=_ci_delivery_dedup,
                ttl_seconds=3600,
            )
            if not claimed:
                raise HTTPException(status_code=409, detail="Duplicate webhook delivery ID")

    try:
        return await ingest_sarif_run(
            db,
            workspace_id=ctx.workspace_id,
            service_name=req.service_name,
            sarif=req.sarif,
            exposure=req.exposure,
            ci_connection_id=req.ci_connection_id,
            external_run_id=req.external_run_id,
            git_sha=req.git_sha,
            branch=req.branch,
            scanner_name=req.scanner_name,
            epss_overrides=req.epss_overrides,
            kev_cves=req.kev_cves,
            actor_id=ctx.user.id,
            actor_email=ctx.user.email,
            actor_type="ci",
        )
    except SarifPayloadTooLargeError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
