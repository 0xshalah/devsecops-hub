from collections.abc import AsyncIterator
from dataclasses import dataclass
import logging
import ssl
from typing import Any
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import settings

logger = logging.getLogger(__name__)

_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def is_postgres_configured() -> bool:
    url = settings.async_database_url
    return url.startswith("postgresql+asyncpg://") and not settings.use_in_memory_auth


def _build_connect_args(url: str) -> dict[str, Any]:
    args: dict[str, Any] = {}
    if url.startswith("postgresql+asyncpg://"):
        if settings.requires_db_ssl:
            args["ssl"] = ssl.create_default_context()
        if settings.db_pooler_mode or settings.is_serverless:
            args["statement_cache_size"] = 0
            args["prepared_statement_cache_size"] = 0
            args["prepared_statement_name_func"] = lambda: f"__asyncpg_{uuid4().hex}__"
    return args


def get_engine() -> AsyncEngine:
    global _engine, _session_factory
    if _engine is None:
        url = settings.async_database_url
        engine_kwargs: dict[str, Any] = {}
        if not url.startswith("sqlite"):
            if settings.db_pooler_mode:
                engine_kwargs["poolclass"] = NullPool
            elif settings.is_serverless:
                engine_kwargs["pool_size"] = 2
                engine_kwargs["max_overflow"] = 3
                engine_kwargs["pool_recycle"] = 240
                engine_kwargs["pool_pre_ping"] = True
                engine_kwargs["pool_timeout"] = 10
            else:
                engine_kwargs["pool_pre_ping"] = True
                engine_kwargs["pool_recycle"] = settings.db_pool_recycle
        else:
            engine_kwargs["pool_pre_ping"] = True
        connect_args = _build_connect_args(url)
        if connect_args:
            engine_kwargs["connect_args"] = connect_args
        _engine = create_async_engine(url, **engine_kwargs)
        _session_factory = async_sessionmaker(_engine, expire_on_commit=False)
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    if _session_factory is None:
        get_engine()
    assert _session_factory is not None
    return _session_factory


def set_engine_override(engine: AsyncEngine) -> None:
    global _engine, _session_factory
    _engine = engine
    _session_factory = async_sessionmaker(engine, expire_on_commit=False)


async def dispose_engine() -> None:
    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
        _engine = None
        _session_factory = None


async def get_db() -> AsyncIterator[AsyncSession]:
    factory = get_session_factory()
    async with factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


get_db_session = get_db


async def check_db_health(session: AsyncSession | None = None) -> bool:
    try:
        if session is not None:
            async with session.begin_nested():
                val = (await session.execute(text("SELECT 1"))).scalar()
                return val == 1
        factory = get_session_factory()
        async with factory() as db:
            val = (await db.execute(text("SELECT 1"))).scalar()
            return val == 1
    except Exception as exc:
        if session is not None:
            await session.rollback()
        logger.warning("Database health check failed: %s", type(exc).__name__)
        return False


@dataclass(frozen=True)
class InsforgeWorkspaceRow:
    id: str
    name: str
    slug: str
    role: str
    mode: str = "personal"


@dataclass(frozen=True)
class InsforgeUserContext:
    user_id: str
    email: str
    full_name: str
    avatar_url: str | None
    active_workspace: InsforgeWorkspaceRow
    workspaces: list[InsforgeWorkspaceRow]


async def _query_user_workspaces(session: AsyncSession, user_uuid: str) -> list[InsforgeWorkspaceRow]:
    stmt = text(
        """
        SELECT w.id::text AS id, w.name, w.slug, COALESCE(w.mode, 'personal') AS mode, wm.role
        FROM public.workspace_memberships wm
        JOIN public.workspaces w ON w.id = wm.workspace_id
        WHERE wm.user_id = CAST(:uid AS uuid)
        ORDER BY wm.created_at ASC
        """
    )
    result = await session.execute(stmt, {"uid": user_uuid})
    return [
        InsforgeWorkspaceRow(id=row.id, name=row.name, slug=row.slug, role=row.role, mode=row.mode)
        for row in result.fetchall()
    ]


async def _query_auth_user_profile(
    session: AsyncSession, user_uuid: str
) -> tuple[str | None, str | None, str | None]:
    try:
        async with session.begin_nested():
            stmt = text(
                """
                SELECT
                    email,
                    profile->>'name' AS full_name,
                    profile->>'avatar_url' AS avatar_url
                FROM auth.users
                WHERE id = CAST(:uid AS uuid)
                LIMIT 1
                """
            )
            row = (await session.execute(stmt, {"uid": user_uuid})).first()
            if row:
                return row.email, row.full_name, row.avatar_url
    except Exception as exc:
        logger.warning("Primary auth.users profile lookup failed: %s", type(exc).__name__)
        try:
            async with session.begin_nested():
                stmt = text("SELECT email FROM auth.users WHERE id = CAST(:uid AS uuid) LIMIT 1")
                row = (await session.execute(stmt, {"uid": user_uuid})).first()
                if row:
                    return row.email, None, None
        except Exception as fallback_exc:
            await session.rollback()
            logger.warning("Fallback auth.users email lookup failed: %s", type(fallback_exc).__name__)
    return None, None, None


async def load_insforge_user_context(
    *,
    user_id: str,
    requested_workspace_id: str | None = None,
    email_hint: str | None = None,
    name_hint: str | None = None,
    avatar_hint: str | None = None,
) -> InsforgeUserContext:
    try:
        normalized_uid = str(UUID(user_id))
    except ValueError as exc:
        raise HTTPException(status_code=401, detail="Invalid InsForge subject claim") from exc

    factory = get_session_factory()
    async with factory() as session:
        db_email, db_name, db_avatar = await _query_auth_user_profile(session, normalized_uid)
        email = (db_email or email_hint or "").strip().lower()
        full_name = (db_name or name_hint or (email.split("@")[0] if email else "User")).strip()
        avatar_url = db_avatar or avatar_hint

        workspaces = await _query_user_workspaces(session, normalized_uid)
        if not workspaces:
            total_ws = int(
                (await session.execute(text("SELECT COUNT(*) FROM public.workspaces"))).scalar() or 0
            )
            if not settings.allow_self_signup and total_ws > 0:
                try:
                    async with session.begin_nested():
                        first_ws_id = (
                            await session.execute(
                                text("SELECT id::text FROM public.workspaces ORDER BY created_at ASC LIMIT 1")
                            )
                        ).scalar()
                        if first_ws_id:
                            await session.execute(
                                text(
                                    """
                                    INSERT INTO public.audit_logs
                                      (workspace_id, actor_type, actor_id, actor_email, action, resource_type, resource_id, metadata)
                                    VALUES
                                      (CAST(:ws_id AS uuid), 'human', CAST(:actor_id AS uuid), :actor_email, 'oauth_login_denied', 'auth_session', :resource_id, CAST(:meta AS jsonb))
                                    """
                                ),
                                {
                                    "ws_id": first_ws_id,
                                    "actor_id": normalized_uid,
                                    "actor_email": email or None,
                                    "resource_id": normalized_uid,
                                    "meta": '{"reason":"invite_required"}',
                                },
                            )
                    await session.commit()
                except Exception as exc:
                    await session.rollback()
                    logger.warning("Failed to record oauth_login_denied audit log: %s", type(exc).__name__)
                raise HTTPException(status_code=403, detail="Invite required for this workspace")

            await session.execute(
                text("SELECT public.bootstrap_personal_workspace(CAST(:uid AS uuid), :email)"),
                {"uid": normalized_uid, "email": email or None},
            )
            await session.commit()
            workspaces = await _query_user_workspaces(session, normalized_uid)

        if not workspaces:
            raise HTTPException(status_code=403, detail="No active workspace membership")

        active = workspaces[0]
        if requested_workspace_id:
            matched = next((w for w in workspaces if w.id == requested_workspace_id), None)
            if matched is None:
                raise HTTPException(status_code=403, detail="Workspace access revoked")
            active = matched

        return InsforgeUserContext(
            user_id=normalized_uid,
            email=email,
            full_name=full_name,
            avatar_url=avatar_url,
            active_workspace=active,
            workspaces=workspaces,
        )
