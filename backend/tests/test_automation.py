from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.database import get_engine
from app.main import app
from app.models.domain import Finding

client = TestClient(app)


def _sample_sarif(rule_id: str = "CVE-2026-77777") -> dict:
    return {
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "trivy",
                        "rules": [
                            {
                                "id": rule_id,
                                "shortDescription": {"text": "Critical dependency vulnerability"},
                                "properties": {"security-severity": "9.4", "tags": ["CWE-644"]},
                            }
                        ],
                    }
                },
                "results": [
                    {
                        "ruleId": rule_id,
                        "message": {"text": "Upgrade package"},
                        "locations": [
                            {
                                "physicalLocation": {
                                    "artifactLocation": {"uri": "requirements.txt"},
                                    "region": {"startLine": 4},
                                }
                            }
                        ],
                    }
                ],
            }
        ],
    }


def test_automation_rule_crud_and_auto_triage(owner_cookies):
    created = client.post(
        "/api/v1/automation/rules",
        json={
            "name": "Auto triage criticals",
            "rule_type": "auto_triage",
            "config": {"min_severity": "P0_CRITICAL", "kev_only": True},
        },
        cookies=owner_cookies,
    )
    assert created.status_code == 201, created.text
    rule_id = created.json()["id"]

    listed = client.get("/api/v1/automation/rules", cookies=owner_cookies)
    assert any(item["id"] == rule_id for item in listed.json()["items"])

    service_id = f"auto-triage-{uuid4().hex[:8]}"
    ingest = client.post(
        "/api/v1/ingest/sarif",
        json={
            "service_id": service_id,
            "exposure": "internet_facing_prod",
            "external_run_id": f"auto-{uuid4().hex[:10]}",
            "scanner_name": "trivy",
            "sarif": _sample_sarif(),
            "kev_cves": ["CVE-2026-77777"],
        },
        cookies=owner_cookies,
    )
    assert ingest.status_code == 200, ingest.text
    service_uuid = ingest.json()["service_id"]

    findings = client.get("/api/v1/findings", params={"service_id": service_uuid}, cookies=owner_cookies)
    assert findings.status_code == 200, findings.text
    assert findings.json()["items"][0]["status"] == "in_progress"

    patched = client.patch(
        f"/api/v1/automation/rules/{rule_id}",
        json={"enabled": False},
        cookies=owner_cookies,
    )
    assert patched.status_code == 200
    assert patched.json()["enabled"] is False

    assert client.delete(f"/api/v1/automation/rules/{rule_id}", cookies=owner_cookies).status_code == 204


def test_auto_archive_moves_old_resolved_findings_to_trash(owner_cookies):
    service_id = f"auto-archive-{uuid4().hex[:8]}"
    ingest = client.post(
        "/api/v1/ingest/sarif",
        json={
            "service_id": service_id,
            "exposure": "internal_prod",
            "external_run_id": f"archive-{uuid4().hex[:10]}",
            "scanner_name": "trivy",
            "sarif": _sample_sarif("CVE-2026-88888"),
        },
        cookies=owner_cookies,
    )
    assert ingest.status_code == 200, ingest.text
    service_uuid = ingest.json()["service_id"]
    listed = client.get("/api/v1/findings", params={"service_id": service_uuid}, cookies=owner_cookies)
    finding_id = listed.json()["items"][0]["id"]

    triage = client.patch(
        f"/api/v1/findings/{finding_id}/triage",
        json={"status": "resolved", "triage_reason": "fixed in test"},
        cookies=owner_cookies,
    )
    assert triage.status_code == 200, triage.text

    async def _age_finding() -> None:
        sf = async_sessionmaker(get_engine(), expire_on_commit=False)
        async with sf() as db:
            row = (
                await db.execute(select(Finding).where(Finding.id == finding_id))
            ).scalar_one()
            row.resolved_at = datetime.now(timezone.utc) - timedelta(days=90)
            await db.commit()

    import asyncio

    asyncio.run(_age_finding())

    rule = client.post(
        "/api/v1/automation/rules",
        json={"name": "Archive after 30 days", "rule_type": "auto_archive", "config": {"days": 30}},
        cookies=owner_cookies,
    )
    assert rule.status_code == 201, rule.text

    run = client.post("/api/v1/automation/run", cookies=owner_cookies)
    assert run.status_code == 200, run.text
    assert run.json()["counts"].get("auto_archive", 0) >= 1

    trash = client.get("/api/v1/trash", cookies=owner_cookies)
    assert any(item["id"] == finding_id for item in trash.json()["items"])

    assert client.delete(f"/api/v1/automation/rules/{rule.json()['id']}", cookies=owner_cookies).status_code == 204


def test_approval_requires_second_owner_and_guards_bulk_archive(owner_cookies):
    rule = client.post(
        "/api/v1/automation/rules",
        json={
            "name": "Protect bulk archive",
            "rule_type": "approval",
            "config": {"actions": ["records.bulk_archive"]},
        },
        cookies=owner_cookies,
    )
    assert rule.status_code == 201, rule.text
    rule_id = rule.json()["id"]

    denied = client.post(
        "/api/v1/records/bulk-archive",
        json={"type": "finding", "ids": ["missing"], "reason": "test"},
        cookies=owner_cookies,
    )
    assert denied.status_code == 409, denied.text

    requested = client.post(
        "/api/v1/approvals",
        json={"action": "records.bulk_archive", "resource_type": "finding", "resource_id": "missing"},
        cookies=owner_cookies,
    )
    assert requested.status_code == 201, requested.text
    approval_id = requested.json()["id"]

    self_decide = client.post(
        f"/api/v1/approvals/{approval_id}/decision",
        json={"decision": "approved"},
        cookies=owner_cookies,
    )
    assert self_decide.status_code == 409, self_decide.text

    listed = client.get("/api/v1/approvals?status=pending", cookies=owner_cookies)
    assert any(item["id"] == approval_id for item in listed.json()["items"])

    assert client.delete(f"/api/v1/automation/rules/{rule_id}", cookies=owner_cookies).status_code == 204
