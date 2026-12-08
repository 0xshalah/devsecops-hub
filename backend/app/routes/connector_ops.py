"""Connector operational routes: webhook secret rotation and revocation (N3) + health SLOs (N4)."""

from collections import defaultdict
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthContext
from app.core.database import get_db
from app.core.metrics import set_gauge
from app.core.rbac import Permission, require_permission
from app.models.domain import CIConnection, WebhookOutboxDelivery
from app.services.connector_secret_service import (
    revoke_previous_webhook_secret,
    rotate_connector_webhook_secret,
)

router = APIRouter(prefix="/api/v1/connectors", tags=["connectors"])

CONNECTOR_SLO_TARGET = 0.99


@router.get("/health-slo")
async def get_connectors_health_slo(
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.CONNECTORS_READ)),
) -> dict[str, Any]:
    conns = (
        await db.execute(
            select(CIConnection).where(
                CIConnection.workspace_id == ctx.workspace_id,
                CIConnection.deleted_at.is_(None),
            )
        )
    ).scalars().all()
    deliveries = (
        await db.execute(
            select(WebhookOutboxDelivery).where(WebhookOutboxDelivery.workspace_id == ctx.workspace_id)
        )
    ).scalars().all()

    by_provider: dict[str, list[CIConnection]] = defaultdict(list)
    for row in conns:
        by_provider[row.provider].append(row)

    deliv_by_provider: dict[str, list[WebhookOutboxDelivery]] = defaultdict(list)
    for row in deliveries:
        deliv_by_provider[row.provider].append(row)

    providers_out: list[dict[str, Any]] = []
    for provider in sorted(by_provider.keys()):
        items = by_provider[provider]
        total = len(items)
        healthy = sum(1 for item in items if item.last_health_status == "healthy")
        degraded = total - healthy
        ratio = round(healthy / total, 4) if total > 0 else 1.0
        set_gauge("connector_health_slo_ratio", ratio, provider=provider)

        d_items = deliv_by_provider.get(provider, [])
        d_total = len(d_items)
        d_ok = sum(1 for d in d_items if d.status == "delivered")
        delivery_ratio = round(d_ok / d_total, 4) if d_total > 0 else 1.0

        providers_out.append(
            {
                "provider": provider,
                "total_connectors": total,
                "healthy_connectors": healthy,
                "degraded_connectors": degraded,
                "health_slo_ratio": ratio,
                "delivery_total": d_total,
                "delivery_success_ratio": delivery_ratio,
                "slo_met": ratio >= CONNECTOR_SLO_TARGET,
            }
        )

    total_all = len(conns)
    healthy_all = sum(1 for item in conns if item.last_health_status == "healthy")
    overall_ratio = round(healthy_all / total_all, 4) if total_all > 0 else 1.0
    return {
        "slo_target": CONNECTOR_SLO_TARGET,
        "overall_health_slo_ratio": overall_ratio,
        "overall_slo_met": overall_ratio >= CONNECTOR_SLO_TARGET,
        "providers": providers_out,
    }


class RotateWebhookSecretRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    new_secret: str | None = Field(default=None, min_length=16, max_length=256)
    grace_minutes: int = Field(default=60, ge=0, le=1440)


@router.post("/{connector_id}/rotate-secret")
async def rotate_secret(
    connector_id: str,
    req: RotateWebhookSecretRequest | None = None,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.CONNECTORS_WRITE)),
) -> dict[str, Any]:
    body = req or RotateWebhookSecretRequest()
    return await rotate_connector_webhook_secret(
        db,
        workspace_id=ctx.workspace_id,
        connector_id=connector_id,
        new_secret=body.new_secret,
        grace_minutes=body.grace_minutes,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
    )


@router.post("/{connector_id}/revoke-previous-secret")
async def revoke_previous_secret(
    connector_id: str,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.CONNECTORS_WRITE)),
) -> dict[str, Any]:
    return await revoke_previous_webhook_secret(
        db,
        workspace_id=ctx.workspace_id,
        connector_id=connector_id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
    )
