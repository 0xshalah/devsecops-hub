"""In-process observability endpoints: correlation traces and latency summary."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.auth import AuthContext
from app.core.metrics import route_latency_summary
from app.core.rbac import Permission, require_permission
from app.core.tracing import trace_store

router = APIRouter(prefix="/api/v1/platform/observability", tags=["observability"])


@router.get("/traces")
async def list_traces(
    limit: int = Query(default=50, ge=1, le=200),
    ctx: AuthContext = Depends(require_permission(Permission.AUDIT_READ)),
) -> dict[str, Any]:
    items = [tr.to_summary() for tr in trace_store.list_for_workspace(ctx.workspace_id, limit=limit)]
    return {
        "items": items,
        "limitation": "In-process bounded buffer; traces reset on restart and are not exported cross-process.",
    }


@router.get("/traces/{trace_id}")
async def get_trace_detail(
    trace_id: str,
    ctx: AuthContext = Depends(require_permission(Permission.AUDIT_READ)),
) -> dict[str, Any]:
    trace = trace_store.get(trace_id.strip().lower())
    if trace is None or trace.workspace_id != ctx.workspace_id:
        raise HTTPException(status_code=404, detail="Trace not found")
    return trace.to_dict()


@router.get("/summary")
async def get_observability_summary(
    _ctx: AuthContext = Depends(require_permission(Permission.AUDIT_READ)),
) -> dict[str, Any]:
    return route_latency_summary()
