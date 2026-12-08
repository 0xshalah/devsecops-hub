"""Webhook delivery store, retry processor, and DLQ replay routes (N2)."""

from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthContext
from app.core.database import get_db
from app.core.rbac import Permission, require_permission
from app.services.webhook_delivery_service import (
    enqueue_webhook_delivery,
    list_webhook_deliveries,
    process_due_deliveries,
    replay_webhook_delivery,
    serialize_delivery,
)

router = APIRouter(prefix="/api/v1/webhooks/deliveries", tags=["webhooks"])


class EnqueueDeliveryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: str = Field(min_length=1, max_length=64)
    event_type: str = Field(min_length=1, max_length=120)
    target_url: str = Field(min_length=1, max_length=512)
    payload: dict[str, Any] = Field(default_factory=dict)
    connector_id: str | None = Field(default=None, max_length=64)
    max_attempts: int = Field(default=3, ge=1, le=10)


class ProcessDeliveriesRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    limit: int = Field(default=20, ge=1, le=100)
    force: bool = False


class ReplayDeliveryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    execute_now: bool = True


@router.get("")
async def get_webhook_deliveries(
    status: Literal["queued", "delivered", "failed", "dead_letter"] | None = Query(default=None),
    provider: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.CONNECTORS_READ)),
) -> dict[str, Any]:
    items = await list_webhook_deliveries(
        db,
        workspace_id=ctx.workspace_id,
        status=status,
        provider=provider,
        limit=limit,
    )
    return {"items": items, "total": len(items)}


@router.post("", status_code=201)
async def create_webhook_delivery(
    req: EnqueueDeliveryRequest,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.CONNECTORS_OPERATE)),
) -> dict[str, Any]:
    row = await enqueue_webhook_delivery(
        db,
        workspace_id=ctx.workspace_id,
        provider=req.provider,
        event_type=req.event_type,
        target_url=req.target_url,
        payload=req.payload,
        connector_id=req.connector_id,
        max_attempts=req.max_attempts,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
    )
    return serialize_delivery(row)


@router.post("/process")
async def trigger_process_deliveries(
    req: ProcessDeliveriesRequest | None = None,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.CONNECTORS_OPERATE)),
) -> dict[str, Any]:
    body = req or ProcessDeliveriesRequest()
    rows = await process_due_deliveries(
        db,
        workspace_id=ctx.workspace_id,
        limit=body.limit,
        force=body.force,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
    )
    return {
        "processed": len(rows),
        "delivered": sum(1 for r in rows if r.status == "delivered"),
        "failed": sum(1 for r in rows if r.status == "failed"),
        "dead_letter": sum(1 for r in rows if r.status == "dead_letter"),
        "items": [serialize_delivery(r) for r in rows],
    }


@router.post("/{delivery_id}/replay")
async def replay_delivery(
    delivery_id: str,
    req: ReplayDeliveryRequest | None = None,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.CONNECTORS_OPERATE)),
) -> dict[str, Any]:
    body = req or ReplayDeliveryRequest()
    row = await replay_webhook_delivery(
        db,
        workspace_id=ctx.workspace_id,
        delivery_id=delivery_id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        execute_now=body.execute_now,
    )
    return serialize_delivery(row)
