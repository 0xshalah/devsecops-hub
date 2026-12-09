"""Phase R2 tests: SARIF ingest emits scan_run/finding/overview events once, and zero events on idempotent replay."""

import httpx
import pytest
from sqlalchemy import select

from app.main import app
from app.models.domain import RealtimeEvent
from app.services.realtime_hub import realtime_hub
from tests.conftest import DEFAULT_TEST_WS_ID
from tests.db_seed import db


def _sample_sarif(rule_id: str = "CWE-89-SQLI") -> dict:
    return {
        "version": "2.1.0",
        "runs": [
            {
                "tool": {"driver": {"name": "semgrep", "rules": [{"id": rule_id}]}},
                "results": [
                    {
                        "ruleId": rule_id,
                        "level": "error",
                        "message": {"text": "SQL injection in query builder"},
                        "locations": [
                            {
                                "physicalLocation": {
                                    "artifactLocation": {"uri": "app/repo.py"},
                                    "region": {"startLine": 42},
                                }
                            }
                        ],
                    }
                ],
            }
        ],
    }


@pytest.mark.asyncio
async def test_ingest_emits_events_once_and_skips_idempotent_replay(owner_cookies):
    realtime_hub.reset_for_tests()
    sub = realtime_hub.subscribe(DEFAULT_TEST_WS_ID, "browser-b")
    transport = httpx.ASGITransport(app=app)
    payload = {
        "service_name": "checkout-api",
        "scanner_name": "semgrep",
        "external_run_id": "ci-run-701",
        "branch": "main",
        "git_sha": "abcdef123456",
        "sarif": _sample_sarif(),
    }
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver", cookies=owner_cookies) as client:
            r1 = await client.post("/api/v1/ingest/sarif", json=payload)
            assert r1.status_code in {200, 201}, r1.text

            first_batch = []
            while not sub.queue.empty():
                first_batch.append(sub.queue.get_nowait())
            types = [e["event_type"] for e in first_batch]
            assert "scan_run.created" in types
            assert "scan_run.completed" in types
            assert "finding.created" in types
            assert "overview.changed" in types
            # Payload hygiene: no raw SARIF or token leaked
            for ev in first_batch:
                assert "sarif" not in ev["payload"]
                assert "raw_sarif" not in ev["payload"]

            # Replay exact same 4-tuple -> MUST NOT emit duplicate realtime events!
            r2 = await client.post("/api/v1/ingest/sarif", json=payload)
            assert r2.status_code in {200, 201}
            assert r2.json().get("idempotent_replay") is True
            assert sub.queue.empty()

        async with db() as session:
            rows = (
                await session.execute(
                    select(RealtimeEvent).where(
                        RealtimeEvent.workspace_id == DEFAULT_TEST_WS_ID,
                        RealtimeEvent.event_type == "scan_run.created",
                    )
                )
            ).scalars().all()
            assert len(rows) == 1
    finally:
        realtime_hub.unsubscribe(sub)
