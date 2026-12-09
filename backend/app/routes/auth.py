import json
import logging
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.core.auth import (
    REFRESH_COOKIE,
    AuthContext,
    auth_store,
    clear_auth_cookies,
    get_active_workspace,
    hash_refresh_token,
    WorkspaceRecord,
    issue_access_token,
    set_active_workspace_cookie,
    set_auth_cookies,
    utcnow,
    verify_password,
)
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db, get_session_factory, is_postgres_configured, load_insforge_user_context
from app.core.rbac import Permission, get_context_permissions, require_permission
from app.models.domain import WorkspaceSettings
from app.services.audit_service import append_audit_log
from app.services.mfa_service import get_enabled_mfa_factor, issue_mfa_challenge_token
from app.services.native_pg_auth import (
    build_pg_auth_context,
    decode_pg_refresh_token,
    issue_pg_refresh_token,
    maybe_seed_demo_jenkins_connector,
    pg_authenticate_password,
    pg_needs_setup,
    pg_register_user,
    pg_setup_owner,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


class SetupRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    full_name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    workspace_name: str = Field(min_length=1, max_length=120)
    mode: Literal["personal", "team"] = "personal"


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    full_name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    workspace_name: str = Field(default="Personal Workspace", min_length=1, max_length=120)


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class SwitchWorkspaceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workspace_id: str = Field(min_length=1, max_length=64)


def _client_meta(request: Request) -> tuple[str, str]:
    ua = request.headers.get("user-agent", "unknown")
    ip = request.client.host if request.client else "127.0.0.1"
    return ua, ip


def _serialize_me(ctx: AuthContext) -> dict[str, Any]:
    return {
        "user": {
            "id": ctx.user.id,
            "email": ctx.user.email,
            "full_name": ctx.user.full_name,
            "avatar_url": ctx.user.avatar_url,
        },
        "active_workspace": {
            "id": ctx.workspace.id,
            "name": ctx.workspace.name,
            "slug": ctx.workspace.slug,
            "mode": ctx.workspace.mode,
            "role": ctx.role,
        },
        "workspaces": ctx.workspaces if ctx.workspaces is not None else auth_store.user_workspaces(ctx.user.id),
        "role": ctx.role,
        "permissions": sorted(p.value for p in get_context_permissions(ctx)),
    }


@router.get("/bootstrap-status")
async def bootstrap_status(db: AsyncSession = Depends(get_db)) -> dict[str, bool]:
    needs_setup = await pg_needs_setup(db) if is_postgres_configured() else (len(auth_store.users) == 0)
    return {
        "needs_setup": needs_setup,
        "allow_self_signup": settings.allow_self_signup,
    }


@router.post("/setup", status_code=201)
async def setup_owner(
    req: SetupRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    ua, ip = _client_meta(request)
    if is_postgres_configured():
        ctx, access, raw_refresh = await pg_setup_owner(
            db,
            email=str(req.email),
            full_name=req.full_name,
            password=req.password,
            workspace_name=req.workspace_name,
            mode=req.mode,
            user_agent=ua,
            ip_address=ip,
        )
        set_auth_cookies(response, access, raw_refresh)
        return _serialize_me(ctx)

    if len(auth_store.users) > 0:
        raise HTTPException(status_code=403, detail="Workspace already initialized")
    try:
        user = auth_store.create_user(email=str(req.email), full_name=req.full_name, password=req.password)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    ws = auth_store.create_workspace(name=req.workspace_name, mode=req.mode, workspace_id="ws_default")
    auth_store.add_membership(user.id, ws.id, "owner")
    ses, raw_refresh = auth_store.create_session(user_id=user.id, workspace_id=ws.id, user_agent=ua, ip_address=ip)
    access = issue_access_token(user.id, ses.id, ws.id, "owner")
    set_auth_cookies(response, access, raw_refresh)
    auth_store.log_audit(workspace_id=ws.id, action="auth.setup_completed", user=user, target_id=ws.id)
    return _serialize_me(AuthContext(user=user, session=ses, workspace=ws, role="owner"))


@router.post("/register", status_code=201)
async def register_user(
    req: RegisterRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    if not settings.allow_self_signup:
        raise HTTPException(status_code=403, detail="Self-signup is disabled on this workspace")
    ua, ip = _client_meta(request)
    if is_postgres_configured():
        ctx, access, raw_refresh = await pg_register_user(
            db,
            email=str(req.email),
            full_name=req.full_name,
            password=req.password,
            workspace_name=req.workspace_name,
            user_agent=ua,
            ip_address=ip,
        )
        set_auth_cookies(response, access, raw_refresh)
        return _serialize_me(ctx)

    try:
        user = auth_store.create_user(email=str(req.email), full_name=req.full_name, password=req.password)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    ws = auth_store.create_workspace(name=req.workspace_name, mode="personal")
    auth_store.add_membership(user.id, ws.id, "owner")
    ses, raw_refresh = auth_store.create_session(user_id=user.id, workspace_id=ws.id, user_agent=ua, ip_address=ip)
    access = issue_access_token(user.id, ses.id, ws.id, "owner")
    set_auth_cookies(response, access, raw_refresh)
    auth_store.log_audit(workspace_id=ws.id, action="auth.registered", user=user, target_id=user.id)
    return _serialize_me(AuthContext(user=user, session=ses, workspace=ws, role="owner"))


@router.post("/login")
async def login(
    req: LoginRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    ua, ip = _client_meta(request)
    norm_email = str(req.email).strip().lower()
    auth_store.check_login_rate_limit(ip, norm_email)

    if is_postgres_configured():
        try:
            ctx, access, raw_refresh = await pg_authenticate_password(
                db,
                email=norm_email,
                password=req.password,
                user_agent=ua,
                ip_address=ip,
            )
        except HTTPException:
            auth_store.record_login_failure(ip, norm_email)
            raise
        ws_settings = await db.get(WorkspaceSettings, ctx.workspace_id)
        if ws_settings is not None and ws_settings.sso_enforced:
            append_audit_log(
                db,
                workspace_id=ctx.workspace_id,
                action="auth.password_login_blocked_sso",
                resource_type="workspace_settings",
                resource_id=ctx.workspace_id,
                actor_id=ctx.user.id,
                actor_email=ctx.user.email,
                metadata={"sso_provider": ws_settings.sso_provider, "ip": ip},
            )
            await db.commit()
            raise HTTPException(
                status_code=403,
                detail="Workspace enforces SSO; local password login is disabled",
            )
        auth_store.clear_login_failures(ip, norm_email)
        mfa_factor = await get_enabled_mfa_factor(db, workspace_id=ctx.workspace_id, user_id=ctx.user.id)
        if mfa_factor is not None:
            challenge = issue_mfa_challenge_token(user_id=ctx.user.id, workspace_id=ctx.workspace_id)
            return {"mfa_required": True, "challenge_token": challenge, "workspace_id": ctx.workspace_id}
        set_auth_cookies(response, access, raw_refresh)
        return _serialize_me(ctx)

    uid = auth_store.users_by_email.get(norm_email)
    user = auth_store.users.get(uid) if uid else None
    if user is None or not user.is_active or not verify_password(req.password, user.password_hash):
        auth_store.record_login_failure(ip, norm_email)
        auth_store.log_audit(workspace_id="ws_default", action="login_failed", actor_email=norm_email, metadata={"ip": ip})
        raise HTTPException(status_code=401, detail="Invalid email or password")

    workspaces = auth_store.user_workspaces(user.id)
    if not workspaces:
        raise HTTPException(status_code=403, detail="No active workspace membership")
    active_ws = auth_store.workspaces[workspaces[0]["id"]]
    role = workspaces[0]["role"]

    ws_settings = await db.get(WorkspaceSettings, active_ws.id)
    if ws_settings is not None and ws_settings.sso_enforced:
        append_audit_log(
            db,
            workspace_id=active_ws.id,
            action="auth.password_login_blocked_sso",
            resource_type="workspace_settings",
            resource_id=active_ws.id,
            actor_id=user.id,
            actor_email=user.email,
            metadata={"sso_provider": ws_settings.sso_provider, "ip": ip},
        )
        await db.commit()
        raise HTTPException(
            status_code=403,
            detail="Workspace enforces SSO; local password login is disabled",
        )

    auth_store.clear_login_failures(ip, norm_email)
    mfa_factor = await get_enabled_mfa_factor(db, workspace_id=active_ws.id, user_id=user.id)
    if mfa_factor is not None:
        challenge = issue_mfa_challenge_token(user_id=user.id, workspace_id=active_ws.id)
        return {"mfa_required": True, "challenge_token": challenge, "workspace_id": active_ws.id}

    ses, raw_refresh = auth_store.create_session(user_id=user.id, workspace_id=active_ws.id, user_agent=ua, ip_address=ip)
    access = issue_access_token(user.id, ses.id, active_ws.id, role)
    set_auth_cookies(response, access, raw_refresh)
    auth_store.log_audit(workspace_id=active_ws.id, action="login_success", user=user, target_id=ses.id, metadata={"ip": ip})
    return _serialize_me(AuthContext(user=user, session=ses, workspace=active_ws, role=role))


@router.post("/refresh")
async def refresh_session(request: Request, response: Response) -> dict[str, Any]:
    raw_refresh = request.cookies.get(REFRESH_COOKIE)
    if not raw_refresh:
        raise HTTPException(status_code=401, detail="Missing refresh cookie")
    if is_postgres_configured():
        try:
            claims = decode_pg_refresh_token(raw_refresh)
        except HTTPException:
            clear_auth_cookies(response)
            raise
        pg_ctx = await load_insforge_user_context(
            user_id=str(claims["sub"]),
            requested_workspace_id=str(claims.get("ws") or "") or None,
        )
        ua, ip = _client_meta(request)
        sid = f"pg_{str(claims.get('jti') or 'ref')[:16]}"
        ctx = build_pg_auth_context(pg_ctx, session_id=sid, user_agent=ua, ip_address=ip)
        access = issue_access_token(ctx.user.id, sid, ctx.workspace.id, ctx.role)
        new_refresh = issue_pg_refresh_token(ctx.user.id, ctx.workspace.id, ctx.role)
        set_auth_cookies(response, access, new_refresh)
        return {"status": "refreshed", "workspace_id": ctx.workspace.id, "role": ctx.role}
    r_hash = hash_refresh_token(raw_refresh)
    sid = auth_store.sessions_by_hash.get(r_hash)
    ses = auth_store.sessions.get(sid) if sid else None
    if ses is None:
        clear_auth_cookies(response)
        raise HTTPException(status_code=401, detail="Invalid refresh token")

    if ses.revoked_at is not None:
        # Reuse detection: revoke entire token family and record security incident
        revoked_count = auth_store.revoke_family(ses.token_family_id)
        user = auth_store.users.get(ses.user_id)
        auth_store.log_audit(
            workspace_id=ses.active_workspace_id,
            action="refresh_token_reuse_detected",
            user=user,
            target_id=ses.token_family_id,
            metadata={"revoked_sessions": revoked_count},
        )
        clear_auth_cookies(response)
        raise HTTPException(status_code=401, detail="Refresh token reuse detected; session family revoked")

    if ses.expires_at <= utcnow():
        clear_auth_cookies(response)
        raise HTTPException(status_code=401, detail="Refresh token expired")

    user = auth_store.users.get(ses.user_id)
    mem = auth_store.memberships.get((ses.user_id, ses.active_workspace_id))
    ws = auth_store.workspaces.get(ses.active_workspace_id)
    if user is None or not user.is_active or mem is None or ws is None:
        clear_auth_cookies(response)
        raise HTTPException(status_code=401, detail="Session no longer valid")

    ses.revoked_at = utcnow()
    ua, ip = _client_meta(request)
    new_ses, new_refresh = auth_store.create_session(
        user_id=user.id,
        workspace_id=ws.id,
        user_agent=ua,
        ip_address=ip,
        token_family_id=ses.token_family_id,
    )
    access = issue_access_token(user.id, new_ses.id, ws.id, mem.role)
    set_auth_cookies(response, access, new_refresh)
    return {"status": "refreshed", "workspace_id": ws.id, "role": mem.role}


@router.post("/logout")
async def logout(response: Response, ctx: AuthContext = Depends(require_permission(Permission.AUTH_SESSION))) -> dict[str, str]:
    ctx.session.revoked_at = utcnow()
    clear_auth_cookies(response)
    auth_store.log_audit(workspace_id=ctx.workspace_id, action="logout", user=ctx.user, target_id=ctx.session.id)
    return {"status": "logged_out"}


@router.post("/logout-all")
async def logout_all(response: Response, ctx: AuthContext = Depends(require_permission(Permission.AUTH_SESSION))) -> dict[str, Any]:
    now = utcnow()
    count = 0
    for ses in auth_store.sessions.values():
        if ses.user_id == ctx.user.id and ses.revoked_at is None:
            ses.revoked_at = now
            count += 1
    clear_auth_cookies(response)
    auth_store.log_audit(workspace_id=ctx.workspace_id, action="logout_all", user=ctx.user, metadata={"revoked": count})
    return {"status": "logged_out_all", "revoked_sessions": count}


@router.get("/me")
async def get_me(ctx: AuthContext = Depends(require_permission(Permission.AUTH_SESSION))) -> dict[str, Any]:
    return _serialize_me(ctx)


@router.post("/ensure-workspace")
async def ensure_workspace(
    request: Request,
    ctx: AuthContext = Depends(require_permission(Permission.AUTH_SESSION)),
) -> dict[str, Any]:
    ua, ip = _client_meta(request)
    auth_flow = request.headers.get("x-auth-flow", "oauth").strip() or "oauth"
    if is_postgres_configured():
        factory = get_session_factory()
        async with factory() as db:
            try:
                await db.execute(
                    text(
                        """
                        INSERT INTO public.audit_logs
                          (workspace_id, actor_type, actor_id, actor_email, action, resource_type, resource_id, metadata)
                        VALUES
                          (CAST(:ws_id AS uuid), 'human', CAST(:actor_id AS uuid), :actor_email, 'oauth_login_success', 'workspace', :resource_id, CAST(:meta AS jsonb))
                        """
                    ),
                    {
                        "ws_id": ctx.workspace_id,
                        "actor_id": ctx.user.id,
                        "actor_email": ctx.user.email,
                        "resource_id": ctx.workspace_id,
                        "meta": json.dumps({"flow": auth_flow[:32], "provider": ctx.auth_provider}),
                    },
                )
                await maybe_seed_demo_jenkins_connector(db, ctx.workspace_id)
                await db.commit()
            except Exception as exc:
                await db.rollback()
                logger.warning("Failed to record oauth_login_success audit log: %s", type(exc).__name__)
    else:
        auth_store.log_audit(
            workspace_id=ctx.workspace_id,
            action="oauth_login_success",
            user=ctx.user,
            target_id=ctx.workspace_id,
            metadata={"flow": auth_flow, "provider": ctx.auth_provider, "ip": ip, "ua": ua[:120]},
        )
    return _serialize_me(ctx)


@router.post("/switch-workspace")
async def switch_workspace(
    req: SwitchWorkspaceRequest, response: Response, ctx: AuthContext = Depends(require_permission(Permission.AUTH_SESSION))
) -> dict[str, Any]:
    if ctx.auth_provider in {"insforge", "local_pg"}:
        available = ctx.workspaces or []
        target = next((w for w in available if w["id"] == req.workspace_id), None)
        if target is None:
            raise HTTPException(status_code=403, detail="Not a member of target workspace")
        set_active_workspace_cookie(response, target["id"])
        new_ws = WorkspaceRecord(
            id=target["id"],
            name=target["name"],
            slug=target["slug"],
            mode=target.get("mode", "personal"),
        )
        return _serialize_me(
            AuthContext(
                user=ctx.user,
                session=ctx.session,
                workspace=new_ws,
                role=target["role"],
                workspaces=available,
                auth_provider=ctx.auth_provider,
            )
        )

    mem = auth_store.memberships.get((ctx.user.id, req.workspace_id))
    ws = auth_store.workspaces.get(req.workspace_id)
    if mem is None or ws is None:
        raise HTTPException(status_code=403, detail="Not a member of target workspace")
    ctx.session.active_workspace_id = ws.id
    access = issue_access_token(ctx.user.id, ctx.session.id, ws.id, mem.role)
    set_auth_cookies(response, access)
    return _serialize_me(AuthContext(user=ctx.user, session=ctx.session, workspace=ws, role=mem.role))
