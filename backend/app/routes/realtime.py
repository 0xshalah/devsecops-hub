"""Self-hosted workspace-scoped SSE stream and polling fallback routes (/api/v1/events/*)."""

import asyncio
from collections.abc import AsyncIterator
from datetime import datetime, timezone
import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthContext, get_active_workspace
from app.core.config import settings
from app.core.database import get_db, get_session_factory
from app.models.domain import RealtimeEvent, WorkspaceMembership
from app.services.realtime_hub import RealtimeConnectionLimitError, realtime_hub
from app.services.realtime_service import serialize_realtime_event

router = APIRouter(prefix="/api/v1", tags=["realtime"])


def _reject_query_tokens_and_mcp(request: Request, ctx: AuthContext) -> None:
    if request.query_params.get("token") or request.query_params.get("access_token"):
        raise HTTPException(status_code=400, detail="Tokens must not be passed in query parameters")
    if ctx.auth_provider == "mcp_token" or ctx.mcp_scopes is not None:
        raise HTTPException(status_code=403, detail="MCP tokens cannot access dashboard realtime streams")


async def _resolve_verified_workspace(
    db: AsyncSession,
    ctx: AuthContext,
    requested_workspace_id: str | None,
) -> str:
    if requested_workspace_id is None or requested_workspace_id == ctx.workspace_id:
        return ctx.workspace_id
    # Cross-workspace requests return 404 (never leak existence of other workspaces)
    member = (
        await db.execute(
            select(WorkspaceMembership.id).where(
                WorkspaceMembership.workspace_id == requested_workspace_id,
                WorkspaceMembership.user_id == ctx.user.id,
            )
        )
    ).scalar_one_or_none()
    if member is None or requested_workspace_id != ctx.workspace_id:
        raise HTTPException(status_code=404, detail="Workspace not found")
    return ctx.workspace_id


def _parse_cursor(last_event_id: str | None, after_sequence: int | None) -> int | None:
    if after_sequence is not None:
        return max(0, int(after_sequence))
    if last_event_id:
        try:
            return max(0, int(last_event_id.strip()))
        except ValueError:
            return None
    return None


def _sse_frame(event_name: str, data: dict[str, Any], *, event_id: int | None = None, retry_ms: int | None = None) -> str:
    lines: list[str] = []
    if retry_ms is not None:
        lines.append(f"retry: {retry_ms}")
    if event_id is not None:
        lines.append(f"id: {event_id}")
    lines.append(f"event: {event_name}")
    lines.append(f"data: {json.dumps(data, separators=(',', ':'))}")
    return "\n".join(lines) + "\n\n"


@router.get("/events/poll")
async def poll_realtime_events(
    request: Request,
    after_sequence: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
    workspace_id: str | None = Query(default=None, max_length=64),
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(get_active_workspace),
) -> JSONResponse:
    _reject_query_tokens_and_mcp(request, ctx)
    ws_id = await _resolve_verified_workspace(db, ctx, workspace_id)

    rows = (
        await db.execute(
            select(RealtimeEvent)
            .where(RealtimeEvent.workspace_id == ws_id, RealtimeEvent.sequence > after_sequence)
            .order_by(RealtimeEvent.sequence.asc())
            .limit(limit + 1)
        )
    ).scalars().all()

    has_more = len(rows) > limit
    page_rows = rows[:limit]
    items = [serialize_realtime_event(r) for r in page_rows]
    next_sequence = items[-1]["sequence"] if items else after_sequence
    return JSONResponse(
        content={
            "items": items,
            "next_sequence": next_sequence,
            "has_more": has_more,
        },
        headers={"Cache-Control": "no-store"},
    )


@router.get("/events/stream")
async def stream_realtime_events(
    request: Request,
    after_sequence: int | None = Query(default=None, ge=0),
    workspace_id: str | None = Query(default=None, max_length=64),
    max_events: int | None = Query(default=None, ge=1, le=500),
    ctx: AuthContext = Depends(get_active_workspace),
) -> StreamingResponse:
    _reject_query_tokens_and_mcp(request, ctx)

    # Validate workspace & read initial cursor/replay using a short-lived DB session (never held open!)
    cursor = _parse_cursor(request.headers.get("last-event-id"), after_sequence)

    # Subscribe BEFORE reading replay rows so no events fall in the gap between DB read and live queue
    try:
        subscriber = realtime_hub.subscribe(ctx.workspace_id, ctx.user.id)
    except RealtimeConnectionLimitError as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc

    replay_items: list[dict[str, Any]] = []
    ready_seq = cursor or 0
    try:
        factory = get_session_factory()
        async with factory() as db:
            ws_id = await _resolve_verified_workspace(db, ctx, workspace_id)
            if cursor is not None:
                rows = (
                    await db.execute(
                        select(RealtimeEvent)
                        .where(RealtimeEvent.workspace_id == ws_id, RealtimeEvent.sequence > cursor)
                        .order_by(RealtimeEvent.sequence.asc())
                        .limit(500)
                    )
                ).scalars().all()
                replay_items = [serialize_realtime_event(r) for r in rows]
                ready_seq = replay_items[-1]["sequence"] if replay_items else cursor
            else:
                max_seq = (
                    await db.execute(
                        select(func.max(RealtimeEvent.sequence)).where(RealtimeEvent.workspace_id == ws_id)
                    )
                ).scalar_one_or_none()
                ready_seq = int(max_seq or 0)
    except Exception:
        realtime_hub.unsubscribe(subscriber)
        raise

    async def event_generator() -> AsyncIterator[str]:
        sent_seqs: set[int] = set()
        emitted_count = 0
        try:
            yield _sse_frame(
                "ready",
                {"status": "live", "workspace_id": ws_id, "last_sequence": ready_seq},
                event_id=ready_seq,
                retry_ms=3000,
            )
            for item in replay_items:
                seq = int(item["sequence"])
                sent_seqs.add(seq)
                yield _sse_frame(item["event_type"], item, event_id=seq)
                emitted_count += 1
                if max_events is not None and emitted_count >= max_events:
                    return

            heartbeat_sec = max(0.05, settings.realtime_heartbeat_seconds)
            while not subscriber.closed:
                if await request.is_disconnected():
                    break
                try:
                    evt = await asyncio.wait_for(subscriber.queue.get(), timeout=heartbeat_sec)
                except asyncio.TimeoutError:
                    yield _sse_frame(
                        "heartbeat",
                        {"ts": datetime.now(timezone.utc).isoformat()},
                    )
                    if max_events is not None and emitted_count >= max_events:
                        return
                    continue

                if evt is None:
                    break
                seq = int(evt.get("sequence") or 0)
                if seq in sent_seqs:
                    continue
                if cursor is not None and seq <= cursor:
                    continue
                sent_seqs.add(seq)
                yield _sse_frame(str(evt["event_type"]), evt, event_id=seq)
                emitted_count += 1
                if max_events is not None and emitted_count >= max_events:
                    return
        finally:
            realtime_hub.unsubscribe(subscriber)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
