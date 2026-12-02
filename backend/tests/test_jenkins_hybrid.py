"""Hybrid Jenkins routing: target metadata, ordered selection, failover, and honest attempt records."""

import httpx
import pytest

from app.models.domain import CIConnection, ServiceCITarget
from app.main import app
from tests.conftest import DEFAULT_TEST_WS_ID
from tests.db_seed import db, make_id, seed_connector, seed_service, seed_workspace


def _client(cookies: dict[str, str]) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test", cookies=cookies
    )


@pytest.mark.asyncio
async def test_hybrid_schema_round_trip():
    async with db() as session:
        await seed_workspace(session, DEFAULT_TEST_WS_ID)
        service_id = make_id("svc-ci")
        await seed_service(session, DEFAULT_TEST_WS_ID, service_id=service_id, name="payments-api")
        row = await seed_connector(
            session,
            DEFAULT_TEST_WS_ID,
            connector_id=make_id("jk-hybrid-schema"),
            provider="jenkins",
            name="Local",
            base_url="http://127.0.0.1:8080",
            environment="local",
            priority=5,
            is_default=True,
            timeout_seconds=7,
        )
        session.add(
            ServiceCITarget(
                id=make_id("svc-ci-target"),
                workspace_id=DEFAULT_TEST_WS_ID,
                service_id=service_id,
                connector_id=row.id,
                job_name="devsecops-hub-ci",
                priority=1,
            )
        )
        await session.commit()

        loaded = await session.get(CIConnection, row.id)
        assert loaded is not None
        assert loaded.environment == "local"
        assert loaded.priority == 5
        assert loaded.is_default is True
        assert loaded.timeout_seconds == 7

        binding = (
            await session.execute(
                ServiceCITarget.__table__.select().where(
                    ServiceCITarget.service_id == service_id
                )
            )
        ).first()
        assert binding is not None
        assert binding.job_name == "devsecops-hub-ci"
