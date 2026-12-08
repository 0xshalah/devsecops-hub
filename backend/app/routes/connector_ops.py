"""Connector operational routes: webhook secret rotation and revocation (N3) + health SLOs (N4)."""

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthContext
from app.core.database import get_db
from app.core.rbac import Permission, require_permission
from app.services.connector_secret_service import (
    revoke_previous_webhook_secret,
    rotate_connector_webhook_secret,
)

router = APIRouter(prefix="/api/v1/connectors", tags=["connectors"])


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
