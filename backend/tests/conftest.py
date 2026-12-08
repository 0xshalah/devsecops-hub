import asyncio
from collections.abc import AsyncIterator
from uuid import NAMESPACE_DNS, uuid4, uuid5

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core import auth as auth_mod
from app.core.auth import ACCESS_COOKIE, AuthStore, issue_access_token
from app.core.config import settings
from app.core.database import dispose_engine, get_db, set_engine_override
from app.core.rate_limit import api_rate_limiter
from app.main import app
from app.models.domain import Base, Workspace

DEFAULT_TEST_WS_ID = str(uuid5(NAMESPACE_DNS, "devsecops-hub.test.ws_default"))


def seed_owner_session(
    store: AuthStore,
    *,
    email: str = "owner@devsecops.local",
    workspace_id: str = DEFAULT_TEST_WS_ID,
    role: str = "owner",
) -> dict[str, str]:
    if email in store.users_by_email:
        user = store.users[store.users_by_email[email]]
    else:
        user = store.create_user(
            email=email,
            full_name="Workspace Owner",
            password="StrongPass!2026#Sec",
            user_id=str(uuid4()),
        )
    if workspace_id not in store.workspaces:
        store.create_workspace(name=f"WS {workspace_id[:8]}", mode="personal", workspace_id=workspace_id)
    store.add_membership(user.id, workspace_id, role)
    ses, _refresh = store.create_session(
        user_id=user.id, workspace_id=workspace_id, user_agent="pytest", ip_address="127.0.0.1"
    )
    token = issue_access_token(user.id, ses.id, workspace_id, role)
    return {ACCESS_COOKIE: token}


@pytest.fixture(autouse=True)
def _reset_auth_and_test_db():
    settings.cookie_secure = False
    settings.allow_self_signup = False
    settings.use_in_memory_auth = True
    auth_mod.auth_store.reset()
    api_rate_limiter.reset()

    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async def _init_schema():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with session_factory() as db:
            db.add(Workspace(id=DEFAULT_TEST_WS_ID, name="Default Test WS", slug="default-test-ws", mode="personal"))
            await db.commit()

    asyncio.run(_init_schema())
    set_engine_override(engine)

    async def _override_get_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    try:
        yield
    finally:
        app.dependency_overrides.pop(get_db, None)
        asyncio.run(dispose_engine())


@pytest_asyncio.fixture
async def db_session() -> AsyncIterator[AsyncSession]:
    """Isolated async session fixture rolled back after each test."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        yield session
        await session.rollback()
    await engine.dispose()


@pytest.fixture
def owner_cookies() -> dict[str, str]:
    return seed_owner_session(auth_mod.auth_store)
