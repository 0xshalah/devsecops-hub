from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.auth import auth_store
from app.main import app
from tests.conftest import DEFAULT_TEST_WS_ID, seed_owner_session

client = TestClient(app)


def _sample_sarif(rule_id: str = "CVE-2026-48710", file_path: str = "backend/requirements.txt", line: int = 14) -> dict:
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
                                "properties": {"security-severity": "9.1", "tags": ["CWE-644", "OWASP-A01:2021"]},
                            }
                        ],
                    }
                },
                "results": [
                    {
                        "ruleId": rule_id,
                        "message": {"text": "Upgrade starlette package"},
                        "locations": [
                            {
                                "physicalLocation": {
                                    "artifactLocation": {"uri": file_path},
                                    "region": {"startLine": line},
                                }
                            }
                        ],
                    }
                ],
            }
        ],
    }


def test_health_ready_executes_select_1_without_leaking_dsn():
    res = client.get("/api/v1/health/ready")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["database"] == "connected"
    assert "postgresql" not in str(body).lower()
    assert "password" not in str(body).lower()


def test_scan_run_4tuple_idempotency_and_non_reset_first_seen_at(owner_cookies):
    payload = {
        "service_id": "tollgate-api",
        "exposure": "internet_facing_prod",
        "external_run_id": "gh-run-1001",
        "git_sha": "abcdef123456",
        "branch": "main",
        "scanner_name": "trivy",
        "sarif": _sample_sarif(),
        "epss_overrides": {"CVE-2026-48710": 0.89},
        "kev_cves": ["CVE-2026-48710"],
    }

    first = client.post("/api/v1/ingest/sarif", json=payload, cookies=owner_cookies)
    assert first.status_code == 200
    first_body = first.json()
    assert first_body["idempotent_replay"] is False
    assert first_body["finding_count"] == 1
    assert first_body["gate"]["decision"] == "FAIL"

    # Replay identical 4-tuple -> idempotent, zero duplicate scan_runs or findings
    replay = client.post("/api/v1/ingest/sarif", json=payload, cookies=owner_cookies)
    assert replay.status_code == 200
    replay_body = replay.json()
    assert replay_body["idempotent_replay"] is True
    assert replay_body["scan_run_id"] == first_body["scan_run_id"]

    listed = client.get("/api/v1/findings", cookies=owner_cookies)
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    finding = listed.json()["items"][0]
    orig_first_seen = finding["first_seen_at"]

    # Resolve finding, then re-ingest on a NEW scan_run -> first_seen_at preserved, status auto-reopened
    triage_res = client.patch(
        f"/api/v1/findings/{finding['id']}/triage",
        json={"status": "resolved", "triage_reason": "Patched in PR #42"},
        cookies=owner_cookies,
    )
    assert triage_res.status_code == 200
    assert triage_res.json()["status"] == "resolved"
    assert triage_res.json()["resolved_at"] is not None

    second_run = {**payload, "external_run_id": "gh-run-1002", "git_sha": "999999aaaaaa"}
    reingest = client.post("/api/v1/ingest/sarif", json=second_run, cookies=owner_cookies)
    assert reingest.status_code == 200
    assert reingest.json()["idempotent_replay"] is False

    after = client.get(f"/api/v1/findings/{finding['id']}", cookies=owner_cookies)
    assert after.status_code == 200
    after_body = after.json()
    assert after_body["first_seen_at"] == orig_first_seen
    assert after_body["status"] == "open"
    assert after_body["resolved_at"] is None


def test_settings_patch_and_triage_write_atomic_audit_logs_and_anti_idor(owner_cookies):
    patch = client.patch(
        "/api/v1/settings",
        json={"max_risk_acceptance_days": 60, "webhook_signing_secret": "super-secret-signing-key-2026"},
        cookies=owner_cookies,
    )
    assert patch.status_code == 200
    body = patch.json()
    assert body["max_risk_acceptance_days"] == 60
    assert "super-secret-signing-key-2026" not in str(body)
    assert body["webhook_signing_secret_masked"].startswith("supe****")

    logs = client.get("/api/v1/audit-logs", cookies=owner_cookies)
    assert logs.status_code == 200
    actions = [entry["action"] for entry in logs.json()["items"]]
    assert "settings.updated" in actions

    # Create connector in default workspace, verify cross-tenant gets 404
    conn = client.post(
        "/api/v1/connectors",
        json={
            "provider": "github",
            "name": "GitHub Prod",
            "base_url": "https://api.github.com",
            "api_token": "ghp_secret_token_value_12345",
        },
        cookies=owner_cookies,
    )
    assert conn.status_code == 201
    conn_id = conn.json()["id"]
    assert "ghp_secret_token_value_12345" not in str(conn.json())

    other_ws_id = str(uuid4())
    other_cookies = seed_owner_session(
        auth_store, email="other@tenant.test", workspace_id=other_ws_id, role="owner"
    )
    cross_del = client.delete(f"/api/v1/connectors/{conn_id}", cookies=other_cookies)
    assert cross_del.status_code == 404


def test_metrics_overview_sql_aggregation_honest_mttr_and_age_buckets(owner_cookies):
    payload = {
        "service_id": "tollgate-web",
        "exposure": "internet_facing_prod",
        "external_run_id": "gh-run-2001",
        "git_sha": "11223344",
        "scanner_name": "trivy",
        "sarif": _sample_sarif(rule_id="CVE-2026-54283", file_path="frontend/package.json", line=42),
        "kev_cves": ["CVE-2026-54283"],
    }
    assert client.post("/api/v1/ingest/sarif", json=payload, cookies=owner_cookies).status_code == 200

    overview = client.get("/api/v1/metrics/overview?window=30d", cookies=owner_cookies)
    assert overview.status_code == 200
    data = overview.json()
    assert data["summary"]["open_total"] == 1
    assert data["summary"]["open_kev_count"] == 1
    # Honest MTTR: no resolved findings yet -> null, never 0
    assert data["mttr"]["kev"]["mean_days"] is None
    assert data["mttr"]["critical"]["mean_days"] is None
    assert data["policy_gate"]["total_runs"] == 1
    assert len(data["age_buckets"]) == 4
    assert data["age_buckets"][0]["bucket"] == "0_7d"
    assert data["age_buckets"][0]["critical"] == 1
