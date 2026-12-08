"""Async background job queue API, DLQ inspection/replay, and worker trigger endpoints."""

from __future__ import annotations

import hmac
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthContext, get_active_workspace
from app.core.config import settings
from app.core.database import get_db
from app.core.metrics import cron_run
from app.core.rbac import Permission, ensure_permission, require_permission
from app.models.domain import BackgroundJob
from app.services.job_queue_service import (
    JOB_STATUSES,
    enqueue_job,
    process_due_jobs,
    refresh_queue_metrics,
    replay_dead_letter_job,
    serialize_job,
)

router = APIRouter(prefix="/api/v1", tags=["jobs"])

JobTypeLiteral = Literal["evidence", "archive", "digest", "retest"]
JobStatusLiteral = Literal["queued", "running", "succeeded", "dead_letter"]

_JOB_TYPE_PERMISSION: dict[str, Permission] = {
    "evidence": Permission.EVIDENCE_EXPORT,
    "archive": Permission.SETTINGS_WRITE_SECURITY,
    "digest": Permission.SETTINGS_WRITE_POLICY,
    "retest": Permission.SCANS_TRIGGER,
}


class EnqueueJobRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    job_type: JobTypeLiteral
    payload: dict[str, Any] = Field(default_factory=dict)
    max_attempts: int = Field(default=3, ge=1, le=10)
    timeout_seconds: int = Field(default=60, ge=1, le=600)


class AsyncEvidenceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    format: Literal["markdown", "pdf"] = "markdown"
    window: str = Field(default="30d", min_length=2, max_length=16)
    service_id: str | None = Field(default=None, max_length=64)


class WorkerRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    limit: int = Field(default=10, ge=1, le=25)


@router.post("/jobs", status_code=202)
async def create_job(
    req: EnqueueJobRequest,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(get_active_workspace),
) -> dict[str, Any]:
    ensure_permission(ctx, _JOB_TYPE_PERMISSION[req.job_type])
    job = await enqueue_job(
        db,
        workspace_id=ctx.workspace_id,
        job_type=req.job_type,
        payload=req.payload,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        max_attempts=req.max_attempts,
        timeout_seconds=req.timeout_seconds,
    )
    return serialize_job(job)


@router.post("/evidence/export/async", status_code=202)
async def export_evidence_async(
    req: AsyncEvidenceRequest,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.EVIDENCE_EXPORT)),
) -> dict[str, Any]:
    job = await enqueue_job(
        db,
        workspace_id=ctx.workspace_id,
        job_type="evidence",
        payload=req.model_dump(),
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
    )
    return serialize_job(job)


@router.get("/jobs")
async def list_jobs(
    status: JobStatusLiteral | None = Query(default=None),
    job_type: JobTypeLiteral | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.METRICS_READ)),
) -> dict[str, Any]:
    stmt = select(BackgroundJob).where(BackgroundJob.workspace_id == ctx.workspace_id)
    if status is not None:
        stmt = stmt.where(BackgroundJob.status == status)
    if job_type is not None:
        stmt = stmt.where(BackgroundJob.job_type == job_type)
    rows = (await db.execute(stmt.order_by(desc(BackgroundJob.created_at)).limit(limit))).scalars().all()

    count_rows = (
        await db.execute(
            select(BackgroundJob.status, func.count(BackgroundJob.id))
            .where(BackgroundJob.workspace_id == ctx.workspace_id)
            .group_by(BackgroundJob.status)
        )
    ).all()
    counts = {st: 0 for st in JOB_STATUSES}
    for st, cnt in count_rows:
        if str(st) in counts:
            counts[str(st)] = int(cnt or 0)
    return {"items": [serialize_job(r) for r in rows], "counts": counts}


@router.get("/jobs/{job_id}")
async def get_job(
    job_id: str,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.METRICS_READ)),
) -> dict[str, Any]:
    row = (
        await db.execute(
            select(BackgroundJob).where(
                BackgroundJob.id == job_id,
                BackgroundJob.workspace_id == ctx.workspace_id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return serialize_job(row)


@router.get("/jobs/{job_id}/artifact")
async def download_job_artifact(
    job_id: str,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.EVIDENCE_EXPORT)),
) -> Response:
    row = (
        await db.execute(
            select(BackgroundJob).where(
                BackgroundJob.id == job_id,
                BackgroundJob.workspace_id == ctx.workspace_id,
            )
        )
    ).scalar_one_or_none()
    if row is None or row.artifact_content is None:
        raise HTTPException(status_code=404, detail="Job artifact not found")
    sha256 = str((row.result_json or {}).get("sha256") or "")
    filename = row.artifact_filename or f"job-{row.id}.bin"
    return Response(
        content=row.artifact_content,
        media_type=row.artifact_media_type or "application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
            "X-Evidence-SHA256": sha256,
        },
    )


@router.post("/jobs/{job_id}/replay", status_code=202)
async def replay_job(
    job_id: str,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.SETTINGS_WRITE_SECURITY)),
) -> dict[str, Any]:
    try:
        row = await replay_dead_letter_job(
            db,
            workspace_id=ctx.workspace_id,
            job_id=job_id,
            actor_id=ctx.user.id,
            actor_email=ctx.user.email,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if row is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return serialize_job(row)


@router.post("/jobs/worker/run")
async def run_workspace_worker(
    req: WorkerRunRequest | None = None,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.SETTINGS_WRITE_SECURITY)),
) -> dict[str, Any]:
    limit = req.limit if req is not None else 10
    ran = await process_due_jobs(db, limit=limit, workspace_id=ctx.workspace_id)
    await refresh_queue_metrics(db)
    return {
        "processed": len(ran),
        "succeeded": sum(1 for j in ran if j.status == "succeeded"),
        "dead_letter": sum(1 for j in ran if j.status == "dead_letter"),
        "requeued": sum(1 for j in ran if j.status == "queued"),
    }


@router.post("/cron/jobs")
async def cron_run_jobs(
    request: Request,
    limit: int = Query(default=25, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    expected = settings.cron_secret.strip()
    auth_header = request.headers.get("authorization", "").strip()
    provided = auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else ""
    if not expected or not provided or not hmac.compare_digest(provided, expected):
        raise HTTPException(status_code=401, detail="Unauthorized cron request")
    with cron_run("jobs"):
        ran = await process_due_jobs(db, limit=limit)
        totals = await refresh_queue_metrics(db)
    return {
        "status": "ok",
        "processed": len(ran),
        "succeeded": sum(1 for j in ran if j.status == "succeeded"),
        "dead_letter": sum(1 for j in ran if j.status == "dead_letter"),
        "queue_totals": totals,
    }
