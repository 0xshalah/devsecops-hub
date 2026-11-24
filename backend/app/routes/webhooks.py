from datetime import datetime, timezone
import json
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.webhook_auth import DeliveryDeduplicator, WebhookAuthError, verify_github_signature
from app.models.domain import CIConnection, ScanRun, Service
from app.services.audit_service import append_audit_log
from app.services.settings_service import get_credential_cipher

router = APIRouter(prefix="/api/v1", tags=["webhooks"])
_github_delivery_dedup = DeliveryDeduplicator(ttl_seconds=3600)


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

    if not _github_delivery_dedup.claim(delivery_id):
        raise HTTPException(status_code=409, detail="Duplicate GitHub webhook delivery (replay rejected)")

    now = datetime.now(timezone.utc)
    if matched_conn is not None:
        matched_conn.last_webhook_at = now

    if event_name != "workflow_run" or str(payload.get("action", "")).lower() != "completed":
        if matched_conn is not None:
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
            svc = Service(
                id=str(uuid4()),
                workspace_id=matched_conn.workspace_id,
                name=svc_name,
                ci_connection_id=matched_conn.id,
            )
            db.add(svc)
            await db.flush()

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

    return {
        "status": "accepted",
        "event": "workflow_run",
        "delivery_id": delivery_id,
        "scan_run_id": recorded_run_id,
    }
