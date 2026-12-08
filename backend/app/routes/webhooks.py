from datetime import datetime, timedelta, timezone
import hmac
import json
import logging
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError, OperationalError, ProgrammingError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.webhook_auth import DeliveryDeduplicator, WebhookAuthError, verify_github_signature
from app.models.domain import CIConnection, ScanRun, Service, WebhookDelivery
from app.services.audit_service import append_audit_log
from app.services.settings_service import get_credential_cipher

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["webhooks"])
_github_delivery_dedup = DeliveryDeduplicator(ttl_seconds=3600)
_gitlab_delivery_dedup = DeliveryDeduplicator(ttl_seconds=3600)


async def claim_webhook_delivery_db(
    db: AsyncSession,
    *,
    delivery_id: str,
    provider: str,
    fallback_dedup: DeliveryDeduplicator,
    ttl_seconds: int = 3600,
) -> bool:
    """Claim a webhook delivery ID in PostgreSQL (stateless/serverless-safe).

    Returns True if newly claimed, False if replayed. Falls back to in-memory
    dedup only if the webhook_deliveries table is unavailable in unit tests.
    """
    cleaned = delivery_id.strip()
    if not cleaned:
        return False
    scoped_key = f"{provider}:{cleaned}"
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(seconds=ttl_seconds)
    try:
        async with db.begin_nested():
            await db.execute(
                delete(WebhookDelivery).where(
                    WebhookDelivery.delivery_id == scoped_key,
                    WebhookDelivery.expires_at <= now,
                )
            )
            db.add(
                WebhookDelivery(
                    delivery_id=scoped_key,
                    provider=provider,
                    received_at=now,
                    expires_at=expires_at,
                )
            )
            await db.flush()
        return True
    except IntegrityError:
        return False
    except (OperationalError, ProgrammingError) as exc:
        logger.warning(
            "webhook_deliveries table unavailable (%s); falling back to process-local dedup",
            type(exc).__name__,
        )
        return fallback_dedup.claim(scoped_key)


@router.post("/webhooks/github", status_code=202)
async def github_actions_webhook(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    raw_body = await request.body()
    sig_256 = request.headers.get("x-hub-signature-256", "").strip()
    delivery_id = request.headers.get("x-github-delivery", "").strip()
    event_name = request.headers.get("x-github-event", "").strip().lower()

    if not sig_256 or not delivery_id:
        raise HTTPException(status_code=401, detail="Missing GitHub webhook signature or delivery ID")

    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid JSON payload") from exc

    repo_full_name = str((payload.get("repository") or {}).get("full_name", "")).strip().lower()

    # Locate matching GitHub Actions connector (if configured) to resolve per-connector secret
    conns = (
        await db.execute(
            select(CIConnection).where(
                CIConnection.provider.in_(["github", "github_actions"]),
                CIConnection.is_active.is_(True),
            )
        )
    ).scalars().all()

    matched_conn: CIConnection | None = None
    cipher = get_credential_cipher()
    for conn in conns:
        cfg = conn.config_json or {}
        owner_repo = f"{cfg.get('owner', '')}/{cfg.get('repo', '')}".strip("/").lower()
        if repo_full_name and owner_repo == repo_full_name:
            matched_conn = conn
            break
    if matched_conn is None and len(conns) == 1:
        matched_conn = conns[0]

    secret = settings.api_token_hmac_secret.strip()
    if matched_conn is not None and matched_conn.webhook_secret_ciphertext:
        try:
            secret = cipher.decrypt(
                matched_conn.webhook_secret_ciphertext,
                workspace_id=matched_conn.workspace_id,
                connector_id=matched_conn.id,
            )
        except Exception as exc:
            raise HTTPException(status_code=401, detail="Webhook secret verification unavailable") from exc

    if not secret:
        raise HTTPException(status_code=401, detail="GitHub webhook secret not configured")

    try:
        verify_github_signature(raw_body, signature_header=sig_256, secret=secret)
    except WebhookAuthError as exc:
        raise HTTPException(status_code=401, detail="Invalid GitHub webhook signature") from exc

    claimed = await claim_webhook_delivery_db(
        db,
        delivery_id=delivery_id,
        provider="github_actions",
        fallback_dedup=_github_delivery_dedup,
        ttl_seconds=3600,
    )
    if not claimed:
        raise HTTPException(status_code=409, detail="Duplicate GitHub webhook delivery (replay rejected)")

    now = datetime.now(timezone.utc)
    if matched_conn is not None:
        matched_conn.last_webhook_at = now

    if event_name != "workflow_run" or str(payload.get("action", "")).lower() != "completed":
        await db.commit()
        return {"status": "ignored", "event": event_name, "delivery_id": delivery_id}

    wf_run = payload.get("workflow_run") or {}
    external_run_id = str(wf_run.get("id", delivery_id))
    commit_sha = str(wf_run.get("head_sha", "")).strip().lower()
    branch = str(wf_run.get("head_branch", "main") or "main").strip()
    scanner_name = str(wf_run.get("name", "github-actions")).strip().lower()[:64] or "github-actions"
    conclusion = str(wf_run.get("conclusion", "success") or "success").lower()

    recorded_run_id: str | None = None
    if matched_conn is not None:
        svc_name = repo_full_name or matched_conn.display_name
        svc = (
            await db.execute(
                select(Service).where(
                    Service.workspace_id == matched_conn.workspace_id,
                    Service.name == svc_name,
                )
            )
        ).scalar_one_or_none()
        if svc is None:
            try:
                async with db.begin_nested():
                    svc = Service(
                        id=str(uuid4()),
                        workspace_id=matched_conn.workspace_id,
                        name=svc_name,
                        ci_connection_id=matched_conn.id,
                    )
                    db.add(svc)
                    await db.flush()
            except IntegrityError:
                svc = (
                    await db.execute(
                        select(Service).where(
                            Service.workspace_id == matched_conn.workspace_id,
                            Service.name == svc_name,
                        )
                    )
                ).scalar_one()

        existing = (
            await db.execute(
                select(ScanRun).where(
                    ScanRun.workspace_id == matched_conn.workspace_id,
                    ScanRun.ci_connection_id == matched_conn.id,
                    ScanRun.external_run_id == external_run_id,
                    ScanRun.commit_sha == commit_sha,
                    ScanRun.scanner_name == scanner_name,
                )
            )
        ).scalar_one_or_none()

        if existing is None:
            run = ScanRun(
                id=str(uuid4()),
                workspace_id=matched_conn.workspace_id,
                service_id=svc.id,
                ci_connection_id=matched_conn.id,
                provider="github_actions",
                external_run_id=external_run_id,
                scanner_name=scanner_name,
                trigger_source="ci_webhook",
                branch=branch,
                commit_sha=commit_sha,
                status="completed" if conclusion == "success" else "failed",
                completed_at=now,
            )
            db.add(run)
            recorded_run_id = run.id
        else:
            recorded_run_id = existing.id

        append_audit_log(
            db,
            workspace_id=matched_conn.workspace_id,
            action="webhook.github.workflow_run",
            resource_type="scan_run",
            resource_id=recorded_run_id,
            actor_id=None,
            actor_email="ci:github_actions",
            metadata={"delivery_id": delivery_id, "external_run_id": external_run_id, "conclusion": conclusion},
        )
        await db.commit()
    else:
        await db.commit()

    return {
        "status": "accepted",
        "event": "workflow_run",
        "delivery_id": delivery_id,
        "scan_run_id": recorded_run_id,
    }


@router.post("/webhooks/gitlab", status_code=202)
async def gitlab_ci_webhook(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    token_header = request.headers.get("x-gitlab-token", "").strip()
    delivery_id = (
        request.headers.get("x-gitlab-event-uuid")
        or request.headers.get("x-dsh-delivery-id")
        or ""
    ).strip()
    if not token_header or not delivery_id:
        raise HTTPException(status_code=401, detail="Missing GitLab webhook token or delivery UUID")

    try:
        payload = json.loads((await request.body()).decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid JSON payload") from exc

    project = payload.get("project") or {}
    project_id = str(project.get("id", "")).strip()
    project_path = str(project.get("path_with_namespace", "")).strip().lower()

    conns = (
        await db.execute(
            select(CIConnection).where(
                CIConnection.provider.in_(["gitlab", "gitlab_ci"]),
                CIConnection.is_active.is_(True),
            )
        )
    ).scalars().all()
    matched_conn: CIConnection | None = None
    for conn in conns:
        cfg = conn.config_json or {}
        if (project_id and str(cfg.get("project_id", "")) == project_id) or (
            project_path and str(cfg.get("path_with_namespace", "")).lower() == project_path
        ):
            matched_conn = conn
            break
    if matched_conn is None and len(conns) == 1:
        matched_conn = conns[0]

    secret = settings.api_token_hmac_secret.strip()
    if matched_conn is not None and matched_conn.webhook_secret_ciphertext:
        try:
            secret = get_credential_cipher().decrypt(
                matched_conn.webhook_secret_ciphertext,
                workspace_id=matched_conn.workspace_id,
                connector_id=matched_conn.id,
            )
        except Exception as exc:
            raise HTTPException(status_code=401, detail="Webhook secret verification unavailable") from exc
    if not secret or not hmac.compare_digest(token_header, secret):
        raise HTTPException(status_code=401, detail="Invalid GitLab webhook token")

    claimed = await claim_webhook_delivery_db(
        db,
        delivery_id=delivery_id,
        provider="gitlab",
        fallback_dedup=_gitlab_delivery_dedup,
        ttl_seconds=3600,
    )
    if not claimed:
        raise HTTPException(status_code=409, detail="Duplicate GitLab webhook delivery (replay rejected)")

    now = datetime.now(timezone.utc)
    if matched_conn is not None:
        matched_conn.last_webhook_at = now
    attrs = payload.get("object_attributes") or {}
    if str(payload.get("object_kind", "")).lower() != "pipeline" or str(attrs.get("status", "")).lower() not in {
        "success",
        "failed",
        "canceled",
    }:
        await db.commit()
        return {"status": "ignored", "event": payload.get("object_kind"), "delivery_id": delivery_id}

    recorded_run_id: str | None = None
    if matched_conn is not None:
        svc_name = project_path or matched_conn.display_name
        svc = (
            await db.execute(
                select(Service).where(Service.workspace_id == matched_conn.workspace_id, Service.name == svc_name)
            )
        ).scalar_one_or_none()
        if svc is None:
            svc = Service(id=str(uuid4()), workspace_id=matched_conn.workspace_id, name=svc_name, ci_connection_id=matched_conn.id)
            db.add(svc)
            await db.flush()
        ext_id = str(attrs.get("id", delivery_id))
        sha = str(attrs.get("sha", "")).strip().lower()
        branch = str(attrs.get("ref", "main") or "main").strip()
        status_val = str(attrs.get("status", "success")).lower()
        run = ScanRun(
            id=str(uuid4()),
            workspace_id=matched_conn.workspace_id,
            service_id=svc.id,
            ci_connection_id=matched_conn.id,
            provider="gitlab",
            external_run_id=ext_id,
            scanner_name="gitlab-ci",
            trigger_source="ci_webhook",
            branch=branch,
            commit_sha=sha,
            status="completed" if status_val == "success" else "failed",
            completed_at=now,
        )
        db.add(run)
        recorded_run_id = run.id
        append_audit_log(
            db,
            workspace_id=matched_conn.workspace_id,
            action="webhook.gitlab.pipeline",
            resource_type="scan_run",
            resource_id=recorded_run_id,
            actor_id=None,
            actor_email="ci:gitlab",
            metadata={"delivery_id": delivery_id, "external_run_id": ext_id, "status": status_val},
        )
    await db.commit()
    return {"status": "accepted", "event": "pipeline", "delivery_id": delivery_id, "scan_run_id": recorded_run_id}
