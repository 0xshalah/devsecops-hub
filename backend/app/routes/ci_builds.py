"""Dashboard CI Builds API: list, snapshot, SSE live stream, paged console, stop/cancel, and artifacts."""

import asyncio
from datetime import datetime, timezone
import json
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthContext
from app.core.config import settings
from app.core.database import get_db
from app.core.rbac import Permission, get_context_permissions, require_any_permission
from app.core.ssrf import SSRFBlockedError
from app.models.domain import (
    AuditLog,
    CIBuild,
    CIBuildArtifact,
    CIBuildLogChunk,
    CIConnection,
    ScanRun,
    Service,
)
from app.services.audit_service import append_audit_log
from app.services.connectors_service import resolve_effective_allowlist
from app.services.jenkins_builds import (
    ArtifactPathError,
    ArtifactTooLargeError,
    cancel_queue_item,
    redact_console_text,
    sanitize_artifact_relative_path,
    sanitize_download_filename,
    stop_build,
    stream_artifact_bytes,
)
from app.services.jenkins_monitor import (
    TERMINAL_BUILD_STATUSES,
    build_event_bus,
    serialize_artifact,
    serialize_build,
)
from app.services.realtime_service import emit_realtime_event
from app.services.settings_service import get_or_create_workspace_settings, sanitize_connector_error

router = APIRouter(prefix="/api/v1/ci/builds", tags=["ci-builds"])

SSE_HEARTBEAT_SECONDS = 15.0


class StopBuildRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(default="Stopped from DevSecOps Hub dashboard", min_length=1, max_length=300)


def _reject_mcp_token(ctx: AuthContext) -> None:
    if ctx.auth_provider == "mcp_token":
        raise HTTPException(status_code=403, detail="MCP tokens cannot access dashboard build endpoints")


async def _get_build_or_404(db: AsyncSession, workspace_id: str, build_id: str) -> CIBuild:
    row = (
        await db.execute(
            select(CIBuild).where(CIBuild.id == build_id, CIBuild.workspace_id == workspace_id)
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="CI build not found")
    return row


def _sse_frame(event_type: str, data: dict[str, Any], event_id: str | None = None) -> str:
    lines: list[str] = []
    if event_id is not None:
        lines.append(f"id: {event_id}")
    lines.append(f"event: {event_type}")
    lines.append(f"data: {json.dumps(data, separators=(',', ':'))}")
    return "\n".join(lines) + "\n\n"


def _parse_iso_dt(raw: str | None) -> datetime | None:
    if not raw or not raw.strip():
        return None
    try:
        dt = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=f"Invalid ISO timestamp: {raw}") from exc


@router.get("")
async def list_ci_builds(
    service_id: str | None = Query(default=None, max_length=64),
    status: str | None = Query(default=None, max_length=32),
    result: str | None = Query(default=None, max_length=32),
    branch: str | None = Query(default=None, max_length=120),
    date_from: str | None = Query(default=None, max_length=64),
    date_to: str | None = Query(default=None, max_length=64),
    q: str | None = Query(default=None, max_length=120),
    sort: Literal["newest", "oldest", "longest"] = Query(default="newest"),
    page: int = Query(default=1, ge=1, le=500),
    page_size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(
        require_any_permission(Permission.SCANS_READ, Permission.CONNECTORS_READ)
    ),
) -> dict[str, Any]:
    _reject_mcp_token(ctx)
    filters: list[Any] = [CIBuild.workspace_id == ctx.workspace_id]
    if service_id:
        filters.append(CIBuild.service_id == service_id)
    if status:
        filters.append(CIBuild.status == status.strip().lower())
    if result:
        filters.append(CIBuild.result == result.strip().lower())
    if branch:
        filters.append(CIBuild.branch.ilike(f"%{branch.strip()}%"))
    dt_from = _parse_iso_dt(date_from)
    dt_to = _parse_iso_dt(date_to)
    if dt_from is not None:
        filters.append(CIBuild.created_at >= dt_from)
    if dt_to is not None:
        filters.append(CIBuild.created_at <= dt_to)
    if q and q.strip():
        term = f"%{q.strip()}%"
        q_clauses: list[Any] = [
            CIBuild.job_name.ilike(term),
            CIBuild.branch.ilike(term),
            CIBuild.commit_sha.ilike(term),
            CIBuild.triggered_by_email.ilike(term),
        ]
        if q.strip().lstrip("#").isdigit():
            q_clauses.append(CIBuild.build_number == int(q.strip().lstrip("#")))
        filters.append(or_(*q_clauses))

    total = int(
        (await db.execute(select(func.count()).select_from(CIBuild).where(*filters))).scalar_one()
    )
    order_col = (
        CIBuild.created_at.asc()
        if sort == "oldest"
        else (desc(func.coalesce(CIBuild.duration_ms, 0)) if sort == "longest" else CIBuild.created_at.desc())
    )
    rows = list(
        (
            await db.execute(
                select(CIBuild)
                .where(*filters)
                .order_by(order_col)
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        .scalars()
        .all()
    )
    service_ids = {r.service_id for r in rows if r.service_id}
    svc_names: dict[str, str] = {}
    if service_ids:
        svc_rows = (
            await db.execute(
                select(Service.id, Service.name).where(
                    Service.workspace_id == ctx.workspace_id, Service.id.in_(service_ids)
                )
            )
        ).all()
        svc_names = {sid: sname for sid, sname in svc_rows}

    items = []
    for row in rows:
        item = serialize_build(row)
        item["service_name"] = svc_names.get(row.service_id) if row.service_id else None
        items.append(item)

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/{build_id}")
async def get_ci_build_detail(
    build_id: str,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(
        require_any_permission(Permission.SCANS_READ, Permission.CONNECTORS_READ)
    ),
) -> dict[str, Any]:
    _reject_mcp_token(ctx)
    build = await _get_build_or_404(db, ctx.workspace_id, build_id)

    service_name: str | None = None
    if build.service_id:
        svc = (
            await db.execute(
                select(Service.name).where(
                    Service.id == build.service_id, Service.workspace_id == ctx.workspace_id
                )
            )
        ).scalar_one_or_none()
        service_name = svc

    artifacts = list(
        (
            await db.execute(
                select(CIBuildArtifact)
                .where(CIBuildArtifact.build_id == build.id)
                .order_by(CIBuildArtifact.file_name.asc())
            )
        )
        .scalars()
        .all()
    )
    linked_runs = list(
        (
            await db.execute(
                select(ScanRun)
                .where(
                    ScanRun.workspace_id == ctx.workspace_id,
                    ScanRun.ci_build_id == build.id,
                    ScanRun.deleted_at.is_(None),
                )
                .order_by(ScanRun.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    audit_ids = [build.id] + ([build.trigger_id] if build.trigger_id else [])
    audit_rows = list(
        (
            await db.execute(
                select(AuditLog)
                .where(
                    AuditLog.workspace_id == ctx.workspace_id,
                    AuditLog.resource_id.in_(audit_ids),
                )
                .order_by(AuditLog.created_at.desc())
                .limit(20)
            )
        )
        .scalars()
        .all()
    )

    payload = serialize_build(build)
    payload["service_name"] = service_name
    payload["artifacts"] = [serialize_artifact(a) for a in artifacts]
    payload["linked_scan_runs"] = [
        {
            "id": r.id,
            "scanner_name": r.scanner_name,
            "external_run_id": r.external_run_id,
            "status": r.status,
            "gate_decision": r.gate_decision,
            "findings_count": r.findings_count,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in linked_runs
    ]
    payload["audit_events"] = [
        {
            "id": a.id,
            "action": a.action,
            "actor_email": a.actor_email,
            "metadata": dict(a.metadata_json or {}),
            "created_at": a.created_at.isoformat() if a.created_at else None,
        }
        for a in audit_rows
    ]
    return payload


@router.get("/{build_id}/log")
async def get_ci_build_log(
    build_id: str,
    after_seq: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    download: bool = Query(default=False),
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(
        require_any_permission(Permission.SCANS_READ, Permission.CONNECTORS_READ)
    ),
) -> Any:
    _reject_mcp_token(ctx)
    build = await _get_build_or_404(db, ctx.workspace_id, build_id)

    if download:
        all_chunks = list(
            (
                await db.execute(
                    select(CIBuildLogChunk)
                    .where(CIBuildLogChunk.build_id == build.id)
                    .order_by(CIBuildLogChunk.seq.asc())
                )
            )
            .scalars()
            .all()
        )
        full_text = "".join(redact_console_text(c.content) for c in all_chunks)
        label = f"build-{build.build_number}" if build.build_number else f"build-{build.id[:8]}"
        fname = sanitize_download_filename(f"{label}-console.txt")
        return PlainTextResponse(
            content=full_text,
            headers={
                "Content-Disposition": f'attachment; filename="{fname}"',
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "private, no-store",
            },
        )

    chunks = list(
        (
            await db.execute(
                select(CIBuildLogChunk)
                .where(CIBuildLogChunk.build_id == build.id, CIBuildLogChunk.seq > after_seq)
                .order_by(CIBuildLogChunk.seq.asc())
                .limit(limit)
            )
        )
        .scalars()
        .all()
    )
    items = [
        {
            "seq": c.seq,
            "start": int(c.start_offset),
            "text": redact_console_text(c.content),
            "created_at": c.created_at.isoformat() if c.created_at else None,
        }
        for c in chunks
    ]
    last_seq = items[-1]["seq"] if items else after_seq
    return {
        "build_id": build.id,
        "status": build.status,
        "log_bytes": int(build.log_bytes or 0),
        "log_truncated": bool(build.log_truncated),
        "last_seq": last_seq,
        "next_start": int(build.log_bytes or 0),
        "chunks": items,
    }


@router.get("/{build_id}/events")
async def stream_ci_build_events(
    build_id: str,
    request: Request,
    after_seq: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(
        require_any_permission(Permission.SCANS_READ, Permission.CONNECTORS_READ)
    ),
) -> StreamingResponse:
    _reject_mcp_token(ctx)
    build = await _get_build_or_404(db, ctx.workspace_id, build_id)

    if not build_event_bus.can_subscribe(ctx.workspace_id):
        raise HTTPException(status_code=429, detail="Too many concurrent build SSE streams for workspace")

    last_evt_hdr = (request.headers.get("last-event-id") or "").strip()
    effective_after = after_seq
    if last_evt_hdr.isdigit():
        effective_after = max(effective_after, int(last_evt_hdr))

    artifacts = list(
        (
            await db.execute(
                select(CIBuildArtifact)
                .where(CIBuildArtifact.build_id == build.id)
                .order_by(CIBuildArtifact.file_name.asc())
            )
        )
        .scalars()
        .all()
    )
    missed_chunks = list(
        (
            await db.execute(
                select(CIBuildLogChunk)
                .where(CIBuildLogChunk.build_id == build.id, CIBuildLogChunk.seq > effective_after)
                .order_by(CIBuildLogChunk.seq.asc())
                .limit(200)
            )
        )
        .scalars()
        .all()
    )
    initial_snapshot = {
        "build": serialize_build(build),
        "stages": list(build.stage_json or []),
        "artifacts": [serialize_artifact(a) for a in artifacts],
        "log_bytes": int(build.log_bytes or 0),
    }
    initial_status = build.status
    initial_result = build.result
    workspace_id = ctx.workspace_id

    async def event_generator():
        q = build_event_bus.subscribe(workspace_id, build_id)
        try:
            yield _sse_frame("snapshot", initial_snapshot)
            for chunk in missed_chunks:
                yield _sse_frame(
                    "log",
                    {
                        "seq": chunk.seq,
                        "start": int(chunk.start_offset),
                        "text": redact_console_text(chunk.content),
                        "next_start": int(chunk.start_offset) + len(chunk.content.encode("utf-8")),
                    },
                    event_id=str(chunk.seq),
                )
            if initial_status in TERMINAL_BUILD_STATUSES:
                yield _sse_frame("done", {"status": initial_status, "result": initial_result})
                return

            while True:
                if await request.is_disconnected():
                    break
                try:
                    msg = await asyncio.wait_for(q.get(), timeout=SSE_HEARTBEAT_SECONDS)
                except asyncio.TimeoutError:
                    yield _sse_frame("heartbeat", {"ts": datetime.now(timezone.utc).isoformat()})
                    continue
                evt_type = str(msg.get("event") or "status")
                evt_data = dict(msg.get("data") or {})
                if evt_type == "log" and isinstance(evt_data.get("text"), str):
                    evt_data["text"] = redact_console_text(evt_data["text"])
                yield _sse_frame(evt_type, evt_data, event_id=msg.get("id"))
                if evt_type == "done":
                    break
        finally:
            build_event_bus.unsubscribe(workspace_id, build_id, q)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-store",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


@router.post("/{build_id}/stop")
async def stop_ci_build(
    build_id: str,
    req: StopBuildRequest | None = None,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(
        require_any_permission(Permission.SCANS_TRIGGER, Permission.CONNECTORS_OPERATE)
    ),
) -> dict[str, Any]:
    _reject_mcp_token(ctx)
    build = await _get_build_or_404(db, ctx.workspace_id, build_id)

    granted = get_context_permissions(ctx)
    if Permission.CONNECTORS_OPERATE not in granted and not build.service_id:
        raise HTTPException(
            status_code=403,
            detail="Only workspace operators can stop non-service builds",
        )
    if build.status in TERMINAL_BUILD_STATUSES:
        raise HTTPException(status_code=409, detail=f"Build is already in terminal state ({build.status})")

    connector = await db.get(CIConnection, build.connector_id) if build.connector_id else None
    if connector is None or connector.workspace_id != ctx.workspace_id:
        raise HTTPException(status_code=400, detail="Jenkins connector for this build is unavailable")

    ws_settings = await get_or_create_workspace_settings(db, ctx.workspace_id, commit=False)
    allowlist = resolve_effective_allowlist(ws_settings.allow_private_connector_hosts)
    reason = req.reason.strip() if req else "Stopped from DevSecOps Hub dashboard"

    try:
        if build.status == "queued" and not build.build_url and build.queue_id:
            http_status = await cancel_queue_item(connector, build.queue_id, allowlist=allowlist)
        elif build.build_url:
            http_status = await stop_build(connector, build.build_url, allowlist=allowlist)
        else:
            raise HTTPException(status_code=409, detail="Build has neither queue ID nor running build reference")
        if http_status >= 400:
            raise RuntimeError(f"Jenkins rejected stop request (HTTP {http_status})")
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001 - surface sanitized failure, never silent no-op
        _, err_msg = sanitize_connector_error(exc)
        append_audit_log(
            db,
            workspace_id=ctx.workspace_id,
            action="ci.build_stop_failed",
            resource_type="ci_build",
            resource_id=build.id,
            actor_id=ctx.user.id,
            actor_email=ctx.user.email,
            metadata={"reason": reason, "error": err_msg},
        )
        await db.commit()
        raise HTTPException(status_code=502, detail=err_msg or "Failed to stop Jenkins build") from exc

    now = datetime.now(timezone.utc)
    build.status = "aborted"
    build.result = "aborted"
    build.completed_at = now
    build.updated_at = now
    build.last_error_sanitized = None
    append_audit_log(
        db,
        workspace_id=ctx.workspace_id,
        action="ci.build_stopped",
        resource_type="ci_build",
        resource_id=build.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        metadata={
            "build_number": build.build_number,
            "job_name": build.job_name,
            "reason": reason,
        },
    )
    await emit_realtime_event(
        db,
        workspace_id=ctx.workspace_id,
        event_type="build.stopped",
        resource_type="ci_build",
        resource_id=build.id,
        payload={
            "id": build.id,
            "service_id": build.service_id,
            "job_name": build.job_name,
            "build_number": build.build_number,
            "status": "aborted",
            "result": "aborted",
        },
    )
    await db.commit()

    serialized = serialize_build(build)
    build_event_bus.publish(build.id, "status", serialized)
    build_event_bus.publish(build.id, "done", {"status": "aborted", "result": "aborted"})
    return serialized


@router.get("/{build_id}/artifacts")
async def list_ci_build_artifacts(
    build_id: str,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(
        require_any_permission(Permission.SCANS_READ, Permission.CONNECTORS_READ)
    ),
) -> dict[str, Any]:
    _reject_mcp_token(ctx)
    build = await _get_build_or_404(db, ctx.workspace_id, build_id)
    rows = list(
        (
            await db.execute(
                select(CIBuildArtifact)
                .where(CIBuildArtifact.build_id == build.id)
                .order_by(CIBuildArtifact.file_name.asc())
            )
        )
        .scalars()
        .all()
    )
    return {"build_id": build.id, "items": [serialize_artifact(r) for r in rows]}


@router.get("/{build_id}/artifacts/{artifact_id}")
async def download_ci_build_artifact(
    build_id: str,
    artifact_id: str,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(
        require_any_permission(Permission.SCANS_READ, Permission.CONNECTORS_READ)
    ),
) -> StreamingResponse:
    _reject_mcp_token(ctx)
    build = await _get_build_or_404(db, ctx.workspace_id, build_id)
    artifact = (
        await db.execute(
            select(CIBuildArtifact).where(
                CIBuildArtifact.id == artifact_id, CIBuildArtifact.build_id == build.id
            )
        )
    ).scalar_one_or_none()
    if artifact is None:
        raise HTTPException(status_code=404, detail="Artifact not found")

    try:
        safe_rel = sanitize_artifact_relative_path(artifact.relative_path)
    except ArtifactPathError as exc:
        raise HTTPException(status_code=400, detail="Invalid artifact path") from exc

    if not build.build_url or not build.connector_id:
        raise HTTPException(status_code=404, detail="Artifact source unavailable")
    connector = await db.get(CIConnection, build.connector_id)
    if connector is None or connector.workspace_id != ctx.workspace_id:
        raise HTTPException(status_code=404, detail="Artifact source unavailable")

    ws_settings = await get_or_create_workspace_settings(db, ctx.workspace_id, commit=False)
    allowlist = resolve_effective_allowlist(ws_settings.allow_private_connector_hosts)
    max_bytes = int(settings.ci_build_max_artifact_bytes or (50 * 1024 * 1024))
    safe_name = sanitize_download_filename(artifact.file_name)

    gen = stream_artifact_bytes(
        connector,
        build.build_url,
        safe_rel,
        allowlist=allowlist,
        max_bytes=max_bytes,
    )
    try:
        first_chunk = await anext(gen, b"")
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Artifact no longer present on Jenkins") from exc
    except ArtifactTooLargeError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except SSRFBlockedError as exc:
        raise HTTPException(status_code=400, detail="Artifact download blocked by SSRF policy") from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail="Failed to fetch artifact from Jenkins") from exc

    async def body_stream():
        if first_chunk:
            yield first_chunk
        async for chunk in gen:
            yield chunk

    return StreamingResponse(
        body_stream(),
        media_type=artifact.content_type or "application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="{safe_name}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )
