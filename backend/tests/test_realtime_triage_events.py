"""Phase R2 tests: finding triage and service create/update emit realtime events atomically."""

import httpx
import pytest

from app.main import app
from app.services.realtime_hub import realtime_hub
from tests.conftest import DEFAULT_TEST_WS_ID


@pytest.mark.asyncio
async def test_triage_and_service_mutations_emit_realtime_events(owner_cookies):
    realtime_hub.reset_for_tests()
    sub = realtime_hub.subscribe(DEFAULT_TEST_WS_ID, "browser-b")
    transport = httpx.ASGITransport(app=app)
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver", cookies=owner_cookies) as client:
            # 1. Create & update service
            svc_res = await client.post(
                "/api/v1/services",
                json={"name": "orders-api", "exposure_tier": "internet_facing_prod", "default_branch": "main"},
            )
            assert svc_res.status_code == 201, svc_res.text
            svc_id = svc_res.json()["id"]

            patch_svc = await client.patch(f"/api/v1/services/{svc_id}", json={"owner_team": "secops"})
            assert patch_svc.status_code == 200

            # 2. Ingest one finding then triage it
            sarif = {
                "version": "2.1.0",
                "runs": [
                    {
                        "tool": {"driver": {"name": "trivy", "rules": [{"id": "CVE-2026-9999"}]}},
                        "results": [
                            {
                                "ruleId": "CVE-2026-9999",
                                "level": "error",
                                "message": {"text": "RCE in dep"},
                                "locations": [
                                    {
                                        "physicalLocation": {
                                            "artifactLocation": {"uri": "package.json"},
                                            "region": {"startLine": 10},
                                        }
                                    }
                                ],
                            }
                        ],
                    }
                ],
            }
            ing = await client.post(
                "/api/v1/ingest/sarif",
                json={
                    "service_name": "orders-api",
                    "scanner_name": "trivy",
                    "external_run_id": "triage-run-1",
                    "branch": "main",
                    "git_sha": "112233445566",
                    "sarif": sarif,
                },
            )
            assert ing.status_code in {200, 201}, ing.text

            # Drain prior events and verify service events were seen
            prior = []
            while not sub.queue.empty():
                prior.append(sub.queue.get_nowait())
            prior_types = {e["event_type"] for e in prior}
            assert "service.created" in prior_types
            assert "service.updated" in prior_types

            findings = (await client.get("/api/v1/findings")).json()["items"]
            fid = findings[0]["id"]

            triage_res = await client.patch(
                f"/api/v1/findings/{fid}/triage",
                json={"status": "in_progress", "triage_reason": "Assigned to backend squad"},
            )
            assert triage_res.status_code == 200, triage_res.text

            triage_events = []
            while not sub.queue.empty():
                triage_events.append(sub.queue.get_nowait())
            t_types = [e["event_type"] for e in triage_events]
            assert "finding.triaged" in t_types
            assert "finding.updated" in t_types
            assert "overview.changed" in t_types
            triaged = next(e for e in triage_events if e["event_type"] == "finding.triaged")
            assert triaged["resource_id"] == fid
            assert triaged["payload"]["status"] == "in_progress"
    finally:
        realtime_hub.unsubscribe(sub)
