from datetime import datetime
from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthContext
from app.core.database import get_db
from app.core.rbac import Permission, require_permission
from app.services.in_app_notification_service import (
    VALID_EVENT_TYPES,
    bulk_delete_user_notifications,
    delete_user_notification,
    list_user_notifications,
    mark_all_notifications_read,
    mark_notification_read,
)
from app.services.settings_service import get_or_create_workspace_settings, utcnow

router = APIRouter(prefix="/api/v1", tags=["notifications"])


class ReadAllRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    up_to: datetime | None = None


class NotificationBulkDeleteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ids: list[str] | None = Field(default=None, max_length=200)
    read_only: bool = False


class NotificationPrefsPatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enable_realtime_toasts: bool | None = None
    muted_event_types: list[str] | None = Field(default=None, max_length=16)


@router.get("/notifications")
async def get_notifications(
    unread_only: bool = Query(default=False),
    event_type: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=30, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.AUTH_SESSION)),
) -> dict[str, Any]:
    if event_type is not None and event_type not in VALID_EVENT_TYPES:
        raise HTTPException(status_code=422, detail="Unknown notification event type")
    return await list_user_notifications(
        db,
        workspace_id=ctx.workspace_id,
        user_id=ctx.user.id,
        unread_only=unread_only,
        event_type=event_type,
        limit=limit,
    )


@router.post("/notifications/{notification_id}/read")
async def read_notification(
    notification_id: str,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.AUTH_SESSION)),
) -> dict[str, Any]:
    return await mark_notification_read(
        db,
        workspace_id=ctx.workspace_id,
        user_id=ctx.user.id,
        notification_id=notification_id,
    )


@router.post("/notifications/read-all")
async def read_all_notifications(
    req: ReadAllRequest | None = Body(default=None),
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.AUTH_SESSION)),
) -> dict[str, Any]:
    return await mark_all_notifications_read(
        db,
        workspace_id=ctx.workspace_id,
        user_id=ctx.user.id,
        up_to=req.up_to if req else None,
    )


@router.delete("/notifications/{notification_id}")
async def delete_notification(
    notification_id: str,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.AUTH_SESSION)),
) -> dict[str, str]:
    return await delete_user_notification(
        db,
        workspace_id=ctx.workspace_id,
        user_id=ctx.user.id,
        notification_id=notification_id,
    )


@router.post("/notifications/bulk-delete")
async def bulk_delete_notifications(
    req: NotificationBulkDeleteRequest,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.AUTH_SESSION)),
) -> dict[str, Any]:
    return await bulk_delete_user_notifications(
        db,
        workspace_id=ctx.workspace_id,
        user_id=ctx.user.id,
        ids=req.ids,
        read_only=req.read_only,
        actor_email=ctx.user.email,
    )


@router.get("/notifications/preferences")
async def get_notification_preferences(
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.AUTH_SESSION)),
) -> dict[str, Any]:
    ws_settings = await get_or_create_workspace_settings(db, ctx.workspace_id)
    routing = dict(ws_settings.notification_routing or {})
    return {
        "enable_realtime_toasts": bool(routing.get("enable_realtime_toasts", True)),
        "muted_event_types": [
            str(x) for x in (routing.get("muted_event_types") or []) if str(x) in VALID_EVENT_TYPES
        ],
    }


@router.patch("/notifications/preferences")
async def update_notification_preferences(
    req: NotificationPrefsPatchRequest,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.SETTINGS_WRITE_POLICY)),
) -> dict[str, Any]:
    ws_settings = await get_or_create_workspace_settings(db, ctx.workspace_id, commit=False)
    routing = dict(ws_settings.notification_routing or {})
    if req.enable_realtime_toasts is not None:
        routing["enable_realtime_toasts"] = req.enable_realtime_toasts
    if req.muted_event_types is not None:
        routing["muted_event_types"] = [e for e in req.muted_event_types if e in VALID_EVENT_TYPES]
    ws_settings.notification_routing = routing
    ws_settings.updated_by = ctx.user.id
    ws_settings.updated_at = utcnow()
    await db.commit()
    return {
        "enable_realtime_toasts": bool(routing.get("enable_realtime_toasts", True)),
        "muted_event_types": list(routing.get("muted_event_types", [])),
    }
