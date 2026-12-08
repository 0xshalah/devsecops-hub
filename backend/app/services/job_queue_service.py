"""DB-backed background job queue with retries, timeouts, DLQ, and Prometheus gauges."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
import re
import time
from typing import Any
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.metrics import inc_counter, observe_histogram, set_gauge
from app.models.domain import BackgroundJob, Finding, Service
from app.services.audit_service import append_audit_log
from app.services.evidence_service import export_evidence_report
from app.services.in_app_notification_service import emit_workspace_notification
from app.services.retention_service import run_sarif_retention_cleanup
from app.services.settings_service import utcnow

JOB_TYPES: tuple[str, ...] = ("evidence", "archive", "digest", "retest")
JOB_STATUSES: tuple[str, ...] = ("queued", "running", "succeeded", "dead_letter")
_JOB_BUCKETS: tuple[float, ...] = (0.05, 0.25, 1.0, 5.0, 15.0, 60.0, 300.0)
_SECRET_RE = re.compile(r"(bearer\s+[a-z0-9._-]+|dsh_[a-z0-9_-]+|ghp_[a-z0-9]+)", re.IGNORECASE)

JobHandler = Callable[[AsyncSession, BackgroundJob], Awaitable[dict[str, Any]]]


def sanitize_job_error(exc: Exception) -> str:
    if isinstance(exc, TimeoutError):
        return f"Job timed out ({exc or 'exceeded timeout_seconds'})"
    raw = f"{type(exc).__name__}: {exc}".replace("\r", " ").replace("\n", " ").strip()
    redacted = _SECRET_RE.sub("[redacted]", raw)
    return redacted[:400]


def serialize_job(job: BackgroundJob) -> dict[str, Any]:
    return {
        "id": job.id,
        "workspace_id": job.workspace_id,
        "job_type": job.job_type,
        "status": job.status,
        "payload": job.payload_json or {},
        "result": job.result_json,
        "has_artifact": job.artifact_content is not None,
        "artifact_filename": job.artifact_filename,
        "artifact_media_type": job.artifact_media_type,
        "attempt_count": job.attempt_count,
        "max_attempts": job.max_attempts,
        "timeout_seconds": job.timeout_seconds,
        "next_attempt_at": job.next_attempt_at.isoformat() if job.next_attempt_at else None,
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "finished_at": job.finished_at.isoformat() if job.finished_at else None,
        "last_error": job.last_error,
        "created_by": job.created_by,
        "created_by_email": job.created_by_email,
        "created_at": job.created_at.isoformat() if job.created_at else None,
        "updated_at": job.updated_at.isoformat() if job.updated_at else None,
    }


async def _handle_evidence(db: AsyncSession, job: BackgroundJob) -> dict[str, Any]:
    payload = job.payload_json or {}
    fmt = str(payload.get("format") or "markdown")
    if fmt not in ("markdown", "pdf"):
        raise ValueError(f"Unsupported evidence format: {fmt}")
    window = str(payload.get("window") or "30d")
    service_id = payload.get("service_id")
    artifact = await export_evidence_report(
        db,
        workspace_id=job.workspace_id,
        fmt=fmt,  # type: ignore[arg-type]
        window=window,
        service_id=str(service_id) if service_id else None,
        actor_id=job.created_by,
        actor_email=job.created_by_email or "worker@system.local",
    )
    job.artifact_content = artifact.content
    job.artifact_filename = artifact.filename
    job.artifact_media_type = artifact.media_type
    return {
        "filename": artifact.filename,
        "media_type": artifact.media_type,
        "sha256": artifact.sha256,
        "size_bytes": len(artifact.content),
    }


async def _handle_archive(db: AsyncSession, job: BackgroundJob) -> dict[str, Any]:
    return await run_sarif_retention_cleanup(
        db,
        workspace_id=job.workspace_id,
        actor_id=job.created_by,
        actor_email=job.created_by_email or "worker@system.local",
        actor_type="system",
    )


async def _handle_digest(db: AsyncSession, job: BackgroundJob) -> dict[str, Any]:
    base_where = (Finding.workspace_id == job.workspace_id, Finding.deleted_at.is_(None), Finding.triage_status == "open")
    open_count = int((await db.execute(select(func.count(Finding.id)).where(*base_where))).scalar_one() or 0)
    kev_count = int(
        (await db.execute(select(func.count(Finding.id)).where(*base_where, Finding.in_kev.is_(True)))).scalar_one()
        or 0
    )
    await emit_workspace_notification(
        db,
        workspace_id=job.workspace_id,
        event_type="security_digest",
        severity="warning" if kev_count > 0 else "info",
        title="Security posture digest ready",
        body=f"{open_count} open findings ({kev_count} KEV).",
        action_url="/dashboard/findings",
        actor_user_id=job.created_by,
        metadata={"open_findings": open_count, "kev_findings": kev_count, "job_id": job.id},
    )
    return {"open_findings": open_count, "kev_findings": kev_count, "notified": True}


async def _handle_retest(db: AsyncSession, job: BackgroundJob) -> dict[str, Any]:
    payload = job.payload_json or {}
    service_id = payload.get("service_id")
    service_name: str | None = None
    if service_id:
        svc = (
            await db.execute(
                select(Service).where(
                    Service.id == str(service_id),
                    Service.workspace_id == job.workspace_id,
                    Service.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if svc is None:
            raise ValueError("Target service not found in workspace")
        service_name = svc.name
    await emit_workspace_notification(
        db,
        workspace_id=job.workspace_id,
        event_type="retest_completed",
        severity="info",
        title=f"Retest job processed{f': {service_name}' if service_name else ''}",
        body="Asynchronous retest request recorded by background worker.",
        action_url="/dashboard/runs",
        actor_user_id=job.created_by,
        metadata={"job_id": job.id, "service_id": service_id, "dry_run": bool(payload.get("dry_run", True))},
    )
    return {
        "service_id": service_id,
        "service_name": service_name,
        "dry_run": bool(payload.get("dry_run", True)),
        "dispatched": True,
    }


DEFAULT_HANDLERS: dict[str, JobHandler] = {
    "evidence": _handle_evidence,
    "archive": _handle_archive,
    "digest": _handle_digest,
    "retest": _handle_retest,
}


async def enqueue_job(
    db: AsyncSession,
    *,
    workspace_id: str,
    job_type: str,
    payload: dict[str, Any],
    actor_id: str | None,
    actor_email: str | None,
    max_attempts: int = 3,
    timeout_seconds: int = 60,
) -> BackgroundJob:
    if job_type not in JOB_TYPES:
        raise ValueError(f"Unsupported job_type: {job_type}")
    now = utcnow()
    row = BackgroundJob(
        id=str(uuid4()),
        workspace_id=workspace_id,
        job_type=job_type,
        status="queued",
        payload_json=dict(payload or {}),
        attempt_count=0,
        max_attempts=max(1, min(int(max_attempts), 10)),
        timeout_seconds=max(1, min(int(timeout_seconds), 600)),
        next_attempt_at=now,
        created_by=actor_id,
        created_by_email=actor_email,
        created_at=now,
        updated_at=now,
    )
    db.add(row)
    append_audit_log(
        db,
        workspace_id=workspace_id,
        action="job.enqueued",
        resource_type="background_job",
        resource_id=row.id,
        actor_id=actor_id,
        actor_email=actor_email,
        metadata={"job_type": job_type, "max_attempts": row.max_attempts, "timeout_seconds": row.timeout_seconds},
    )
    await db.commit()
    await db.refresh(row)
    inc_counter("job_queue_enqueued_total", job_type=job_type)
    return row


async def _run_single_job(
    db: AsyncSession,
    job: BackgroundJob,
    *,
    handlers: dict[str, JobHandler],
    backoff_base_seconds: float,
) -> BackgroundJob:
    now = utcnow()
    job.status = "running"
    job.attempt_count = int(job.attempt_count or 0) + 1
    job.started_at = now
    job.updated_at = now
    await db.flush()

    handler = handlers.get(job.job_type)
    started = time.perf_counter()
    try:
        if handler is None:
            raise ValueError(f"No handler registered for job_type={job.job_type}")
        result = await asyncio.wait_for(handler(db, job), timeout=float(job.timeout_seconds))
    except Exception as exc:
        elapsed = time.perf_counter() - started
        reason = "timeout" if isinstance(exc, TimeoutError) else "error"
        observe_histogram("job_queue_duration_seconds", elapsed, _JOB_BUCKETS, job_type=job.job_type)
        inc_counter("job_queue_failures_total", job_type=job.job_type, reason=reason)
        finished = utcnow()
        job.last_error = sanitize_job_error(exc)
        job.updated_at = finished
        if job.attempt_count >= job.max_attempts:
            job.status = "dead_letter"
            job.finished_at = finished
            inc_counter("job_queue_dlq_transitions_total", job_type=job.job_type)
            append_audit_log(
                db,
                workspace_id=job.workspace_id,
                action="job.dead_lettered",
                resource_type="background_job",
                resource_id=job.id,
                actor_type="system",
                actor_email="worker@system.local",
                metadata={"job_type": job.job_type, "attempts": job.attempt_count, "error": job.last_error},
            )
        else:
            delay = min(300.0, backoff_base_seconds * (2 ** max(0, job.attempt_count - 1)))
            job.status = "queued"
            job.next_attempt_at = finished + timedelta(seconds=delay)
            job.finished_at = None
        await db.commit()
        await db.refresh(job)
        return job

    elapsed = time.perf_counter() - started
    finished = utcnow()
    job.status = "succeeded"
    job.result_json = result
    job.last_error = None
    job.finished_at = finished
    job.updated_at = finished
    observe_histogram("job_queue_duration_seconds", elapsed, _JOB_BUCKETS, job_type=job.job_type)
    inc_counter("job_queue_completed_total", job_type=job.job_type, status="succeeded")
    append_audit_log(
        db,
        workspace_id=job.workspace_id,
        action="job.succeeded",
        resource_type="background_job",
        resource_id=job.id,
        actor_type="system",
        actor_email="worker@system.local",
        metadata={"job_type": job.job_type, "attempts": job.attempt_count},
    )
    await db.commit()
    await db.refresh(job)
    return job


async def process_due_jobs(
    db: AsyncSession,
    *,
    limit: int = 10,
    workspace_id: str | None = None,
    now: datetime | None = None,
    handlers: dict[str, JobHandler] | None = None,
    backoff_base_seconds: float = 2.0,
) -> list[BackgroundJob]:
    current = utcnow() if now is None else now
    stmt = (
        select(BackgroundJob)
        .where(BackgroundJob.status == "queued", BackgroundJob.next_attempt_at <= current)
        .order_by(BackgroundJob.next_attempt_at.asc(), BackgroundJob.created_at.asc())
        .limit(max(1, min(limit, 50)))
    )
    if workspace_id is not None:
        stmt = stmt.where(BackgroundJob.workspace_id == workspace_id)
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        stmt = stmt.with_for_update(skip_locked=True)

    due = list((await db.execute(stmt)).scalars().all())
    merged_handlers = {**DEFAULT_HANDLERS, **(handlers or {})}
    processed: list[BackgroundJob] = []
    for job in due:
        processed.append(
            await _run_single_job(
                db, job, handlers=merged_handlers, backoff_base_seconds=backoff_base_seconds
            )
        )
    return processed


async def replay_dead_letter_job(
    db: AsyncSession,
    *,
    workspace_id: str,
    job_id: str,
    actor_id: str | None,
    actor_email: str | None,
) -> BackgroundJob | None:
    row = (
        await db.execute(
            select(BackgroundJob).where(
                BackgroundJob.id == job_id,
                BackgroundJob.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        return None
    if row.status != "dead_letter":
        raise ValueError(f"Only dead_letter jobs can be replayed (current status={row.status})")
    now = utcnow()
    row.status = "queued"
    row.attempt_count = 0
    row.next_attempt_at = now
    row.finished_at = None
    row.last_error = None
    row.updated_at = now
    append_audit_log(
        db,
        workspace_id=workspace_id,
        action="job.replayed",
        resource_type="background_job",
        resource_id=row.id,
        actor_id=actor_id,
        actor_email=actor_email,
        metadata={"job_type": row.job_type},
    )
    await db.commit()
    await db.refresh(row)
    inc_counter("job_queue_replayed_total", job_type=row.job_type)
    return row


async def refresh_queue_metrics(db: AsyncSession) -> dict[str, int]:
    rows = (
        await db.execute(
            select(BackgroundJob.job_type, BackgroundJob.status, func.count(BackgroundJob.id)).group_by(
                BackgroundJob.job_type, BackgroundJob.status
            )
        )
    ).all()
    grid: dict[tuple[str, str], int] = {(jt, st): 0 for jt in JOB_TYPES for st in JOB_STATUSES}
    totals: dict[str, int] = {st: 0 for st in JOB_STATUSES}
    for jt, st, cnt in rows:
        count = int(cnt or 0)
        grid[(str(jt), str(st))] = count
        if str(st) in totals:
            totals[str(st)] += count
    for (jt, st), count in grid.items():
        set_gauge("job_queue_depth", count, job_type=jt, status=st)
    set_gauge("job_queue_dlq_depth", totals["dead_letter"])
    return totals
