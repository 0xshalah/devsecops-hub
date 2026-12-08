from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from app.core.config import settings
from app.core.rbac import Permission, require_permission
from app.core.auth import (
    AuthContext,
    auth_store,
    # permission-guarded via rbac
    hash_password,
    utcnow,
    verify_password,
)

router = APIRouter(prefix="/api/v1/profile", tags=["profile"])


class ProfilePatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    full_name: str | None = Field(default=None, min_length=1, max_length=120)
    avatar_url: str | None = Field(default=None, max_length=512)


class ChangePasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=12, max_length=128)


@router.patch("")
async def update_profile(req: ProfilePatchRequest, ctx: AuthContext = Depends(require_permission(Permission.PROFILE_SELF))) -> dict[str, Any]:
    if req.full_name is not None:
        ctx.user.full_name = req.full_name.strip()
    if req.avatar_url is not None:
        ctx.user.avatar_url = req.avatar_url.strip() or None
    ctx.user.updated_at = utcnow()
    return {
        "id": ctx.user.id,
        "email": ctx.user.email,
        "full_name": ctx.user.full_name,
        "avatar_url": ctx.user.avatar_url,
    }


@router.post("/change-password")
async def change_password(
    req: ChangePasswordRequest, ctx: AuthContext = Depends(require_permission(Permission.PROFILE_SELF))
) -> dict[str, Any]:
    if not verify_password(req.current_password, ctx.user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    try:
        ctx.user.password_hash = hash_password(req.new_password)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    ctx.user.updated_at = utcnow()

    now = utcnow()
    revoked_others = 0
    for ses in auth_store.sessions.values():
        if ses.user_id == ctx.user.id and ses.id != ctx.session.id and ses.revoked_at is None:
            ses.revoked_at = now
            revoked_others += 1

    auth_store.log_audit(
        workspace_id=ctx.workspace_id,
        action="password_changed",
        user=ctx.user,
        target_id=ctx.user.id,
        metadata={"revoked_other_sessions": revoked_others},
    )
    return {"status": "password_updated", "revoked_other_sessions": revoked_others}


def _device_label(ua: str) -> str:
    low = (ua or "").lower()
    if "chrome" in low or "edg" in low:
        return "Desktop Browser (Chromium)"
    if "firefox" in low:
        return "Desktop Browser (Firefox)"
    if "safari" in low and "chrome" not in low:
        return "Browser (Safari)"
    if "curl" in low or "python" in low or "httpx" in low:
        return "CLI / API Client"
    return "Web Client"


@router.get("/sessions")
async def list_sessions(ctx: AuthContext = Depends(require_permission(Permission.PROFILE_SELF))) -> dict[str, Any]:
    now = utcnow()
    items = []
    for ses in auth_store.sessions.values():
        if ses.user_id == ctx.user.id and ses.revoked_at is None and ses.expires_at > now:
            idle_seconds = max(0, int((now - ses.last_seen_at).total_seconds()))
            items.append(
                {
                    "id": ses.id,
                    "user_agent": ses.user_agent,
                    "device_label": _device_label(ses.user_agent),
                    "ip_address": ses.ip_address,
                    "active_workspace_id": ses.active_workspace_id,
                    "last_seen_at": ses.last_seen_at.isoformat(),
                    "idle_seconds": idle_seconds,
                    "created_at": ses.created_at.isoformat(),
                    "is_current": ses.id == ctx.session.id,
                }
            )
    items.sort(key=lambda s: (not s["is_current"], s["last_seen_at"]), reverse=False)
    return {"items": items, "idle_timeout_minutes": settings.session_idle_timeout_minutes}


@router.delete("/sessions")
async def revoke_all_sessions(
    keep_current: bool = Query(default=False),
    ctx: AuthContext = Depends(require_permission(Permission.PROFILE_SELF)),
) -> dict[str, Any]:
    now = utcnow()
    revoked = 0
    for ses in auth_store.sessions.values():
        if ses.user_id == ctx.user.id and ses.revoked_at is None:
            if keep_current and ses.id == ctx.session.id:
                continue
            ses.revoked_at = now
            revoked += 1
    auth_store.log_audit(
        workspace_id=ctx.workspace_id,
        action="sessions_revoked_all",
        user=ctx.user,
        target_id=ctx.user.id,
        metadata={"revoked": revoked, "keep_current": keep_current},
    )
    return {"status": "revoked", "revoked_count": revoked, "keep_current": keep_current}


@router.delete("/sessions/{session_id}")
async def revoke_session(
    session_id: str, ctx: AuthContext = Depends(require_permission(Permission.PROFILE_SELF))
) -> dict[str, str]:
    ses = auth_store.sessions.get(session_id)
    if ses is None or ses.user_id != ctx.user.id:
        raise HTTPException(status_code=404, detail="Session not found")
    ses.revoked_at = utcnow()
    auth_store.log_audit(
        workspace_id=ctx.workspace_id,
        action="session_revoked",
        user=ctx.user,
        target_id=session_id,
    )
    return {"status": "revoked", "session_id": session_id}
