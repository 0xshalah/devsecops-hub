"""PostgreSQL-backed native authentication and demo Jenkins connector seeding.

Enables zero-BaaS self-hosted deployments (Docker Compose, staging, air-gapped VPS) to run
/setup, /register, /login, /refresh, and /dashboard/* directly against PostgreSQL 16 without
requiring an external InsForge instance.
"""

from datetime import timedelta
import json
import logging
import re
from typing import Any
from uuid import UUID, uuid4

from fastapi import HTTPException
import jwt
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import (
    AuthContext,
    SessionRecord,
    UserRecord,
    WorkspaceRecord,
    hash_password,
    issue_access_token,
    utcnow,
    verify_password,
)
from app.core.config import settings
from app.core.database import InsforgeUserContext, load_insforge_user_context
from app.models.domain import CIConnection
from app.services.settings_service import get_credential_cipher

logger = logging.getLogger(__name__)
_SLUG_RE = re.compile(r"[^a-z0-9]+")


def _slugify(name: str, suffix: str) -> str:
    base = _SLUG_RE.sub("-", (name or "workspace").strip().lower()).strip("-")[:40] or "workspace"
    return f"{base}-{suffix[:8]}"


def issue_pg_refresh_token(user_id: str, workspace_id: str, role: str) -> str:
    now = utcnow()
    payload = {
        "sub": user_id,
        "ws": workspace_id,
        "role": role,
        "type": "pg_refresh",
        "jti": uuid4().hex,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(days=settings.refresh_token_expire_days)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def decode_pg_refresh_token(raw_token: str) -> dict[str, Any]:
    try:
        claims = jwt.decode(raw_token, settings.jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired refresh token") from exc
    if claims.get("type") != "pg_refresh" or not claims.get("sub"):
        raise HTTPException(status_code=401, detail="Invalid refresh token")
    return claims


def build_pg_auth_context(
    pg_ctx: InsforgeUserContext,
    *,
    session_id: str,
    user_agent: str = "browser",
    ip_address: str = "127.0.0.1",
) -> AuthContext:
    now = utcnow()
    user = UserRecord(
        id=pg_ctx.user_id,
        email=pg_ctx.email,
        full_name=pg_ctx.full_name,
        password_hash="",
        avatar_url=pg_ctx.avatar_url,
    )
    ws = WorkspaceRecord(
        id=pg_ctx.active_workspace.id,
        name=pg_ctx.active_workspace.name,
        slug=pg_ctx.active_workspace.slug,
        mode=pg_ctx.active_workspace.mode,
    )
    ses = SessionRecord(
        id=session_id,
        user_id=user.id,
        active_workspace_id=ws.id,
        refresh_token_hash="",
        token_family_id=session_id,
        user_agent=user_agent[:256],
        ip_address=ip_address[:64],
        expires_at=now + timedelta(minutes=settings.access_token_expire_minutes),
        last_seen_at=now,
        created_at=now,
    )
    workspaces = [
        {"id": w.id, "name": w.name, "slug": w.slug, "mode": w.mode, "role": w.role}
        for w in pg_ctx.workspaces
    ]
    return AuthContext(
        user=user,
        session=ses,
        workspace=ws,
        role=pg_ctx.active_workspace.role,
        workspaces=workspaces,
        auth_provider="local_pg",
    )


async def maybe_seed_demo_jenkins_connector(db: AsyncSession, workspace_id: str) -> bool:
    """Idempotently register the local demo Jenkins connector when DEMO_JENKINS_URL is set."""
    demo_url = (settings.demo_jenkins_url or "").strip().rstrip("/")
    demo_creds = (settings.demo_jenkins_credentials or "").strip()
    if not demo_url or not demo_creds:
        return False
    existing = (
        await db.execute(
            select(CIConnection.id).where(
                CIConnection.workspace_id == workspace_id,
                CIConnection.provider == "jenkins",
                CIConnection.deleted_at.is_(None),
            )
        )
    ).first()
    if existing is not None:
        return False

    conn_id = str(uuid4())
    ciphertext = get_credential_cipher().encrypt(
        demo_creds, workspace_id=workspace_id, connector_id=conn_id
    )
    now = utcnow()
    row = CIConnection(
        id=conn_id,
        workspace_id=workspace_id,
        provider="jenkins",
        display_name="Local Demo Jenkins",
        base_url=demo_url,
        credentials_ciphertext=ciphertext,
        is_active=True,
        last_health_status="unknown",
        config_json={"job_name": (settings.demo_jenkins_job or "devsecops-hub-ci").strip()},
        environment="local",
        priority=10,
        is_default=True,
        timeout_seconds=15,
        created_at=now,
        updated_at=now,
    )
    db.add(row)
    return True


async def pg_needs_setup(db: AsyncSession) -> bool:
    count = int((await db.execute(text("SELECT COUNT(*) FROM public.workspaces"))).scalar() or 0)
    return count == 0


async def _create_pg_user_and_workspace(
    db: AsyncSession,
    *,
    email: str,
    full_name: str,
    password: str,
    workspace_name: str,
    mode: str,
) -> tuple[str, str]:
    norm_email = email.strip().lower()
    existing = (
        await db.execute(
            text("SELECT id::text FROM auth.users WHERE lower(email) = :email LIMIT 1"),
            {"email": norm_email},
        )
    ).first()
    if existing is not None:
        raise HTTPException(status_code=409, detail="Email is already registered")

    try:
        pw_hash = hash_password(password)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    user_id = str(uuid4())
    ws_id = str(uuid4())
    slug = _slugify(workspace_name, ws_id)
    profile_json = json.dumps({"name": full_name.strip(), "password_hash": pw_hash})

    await db.execute(
        text(
            """
            INSERT INTO auth.users (id, email, profile)
            VALUES (CAST(:uid AS uuid), :email, CAST(:profile AS jsonb))
            """
        ),
        {"uid": user_id, "email": norm_email, "profile": profile_json},
    )
    await db.execute(
        text(
            """
            INSERT INTO public.workspaces (id, name, slug, mode, created_by)
            VALUES (CAST(:wid AS uuid), :name, :slug, :mode, CAST(:uid AS uuid))
            """
        ),
        {"wid": ws_id, "name": workspace_name.strip(), "slug": slug, "mode": mode, "uid": user_id},
    )
    await db.execute(
        text(
            """
            INSERT INTO public.workspace_memberships (workspace_id, user_id, role)
            VALUES (CAST(:wid AS uuid), CAST(:uid AS uuid), 'owner')
            """
        ),
        {"wid": ws_id, "uid": user_id},
    )
    await db.execute(
        text(
            """
            INSERT INTO public.workspace_settings (workspace_id)
            VALUES (CAST(:wid AS uuid))
            ON CONFLICT (workspace_id) DO NOTHING
            """
        ),
        {"wid": ws_id},
    )
    try:
        await maybe_seed_demo_jenkins_connector(db, ws_id)
    except Exception as exc:  # noqa: BLE001 - demo connector seed is best-effort
        logger.warning("Demo Jenkins connector seed skipped: %s", type(exc).__name__)
    await db.commit()
    return user_id, ws_id


async def pg_setup_owner(
    db: AsyncSession,
    *,
    email: str,
    full_name: str,
    password: str,
    workspace_name: str,
    mode: str,
    user_agent: str,
    ip_address: str,
) -> tuple[AuthContext, str, str]:
    if not await pg_needs_setup(db):
        raise HTTPException(status_code=403, detail="Workspace already initialized")
    user_id, ws_id = await _create_pg_user_and_workspace(
        db,
        email=email,
        full_name=full_name,
        password=password,
        workspace_name=workspace_name,
        mode=mode,
    )
    pg_ctx = await load_insforge_user_context(user_id=user_id, requested_workspace_id=ws_id)
    sid = f"pg_{uuid4().hex[:16]}"
    ctx = build_pg_auth_context(pg_ctx, session_id=sid, user_agent=user_agent, ip_address=ip_address)
    access = issue_access_token(ctx.user.id, sid, ctx.workspace.id, ctx.role)
    refresh = issue_pg_refresh_token(ctx.user.id, ctx.workspace.id, ctx.role)
    return ctx, access, refresh


async def pg_register_user(
    db: AsyncSession,
    *,
    email: str,
    full_name: str,
    password: str,
    workspace_name: str,
    user_agent: str,
    ip_address: str,
) -> tuple[AuthContext, str, str]:
    user_id, ws_id = await _create_pg_user_and_workspace(
        db,
        email=email,
        full_name=full_name,
        password=password,
        workspace_name=workspace_name,
        mode="personal",
    )
    pg_ctx = await load_insforge_user_context(user_id=user_id, requested_workspace_id=ws_id)
    sid = f"pg_{uuid4().hex[:16]}"
    ctx = build_pg_auth_context(pg_ctx, session_id=sid, user_agent=user_agent, ip_address=ip_address)
    access = issue_access_token(ctx.user.id, sid, ctx.workspace.id, ctx.role)
    refresh = issue_pg_refresh_token(ctx.user.id, ctx.workspace.id, ctx.role)
    return ctx, access, refresh


async def pg_authenticate_password(
    db: AsyncSession,
    *,
    email: str,
    password: str,
    user_agent: str,
    ip_address: str,
) -> tuple[AuthContext, str, str]:
    norm_email = email.strip().lower()
    row = (
        await db.execute(
            text(
                """
                SELECT id::text AS id, profile->>'password_hash' AS password_hash
                FROM auth.users
                WHERE lower(email) = :email
                LIMIT 1
                """
            ),
            {"email": norm_email},
        )
    ).first()
    if row is None or not row.password_hash or not verify_password(password, row.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    pg_ctx = await load_insforge_user_context(user_id=str(UUID(row.id)), email_hint=norm_email)
    sid = f"pg_{uuid4().hex[:16]}"
    ctx = build_pg_auth_context(pg_ctx, session_id=sid, user_agent=user_agent, ip_address=ip_address)
    access = issue_access_token(ctx.user.id, sid, ctx.workspace.id, ctx.role)
    refresh = issue_pg_refresh_token(ctx.user.id, ctx.workspace.id, ctx.role)
    return ctx, access, refresh
