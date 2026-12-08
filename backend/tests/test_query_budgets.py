import asyncio
from contextlib import contextmanager
from datetime import timedelta
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.engine import Engine

from app.core import auth as auth_mod
from app.core.database import get_session_factory
from app.main import app
from app.models.domain import (
    ArtifactAttestation,
    AuditLog,
    AutomationRule,
    CIConnection,
    Finding,
    LegalHold,
    PolicyGate,
    SBOMComponent,
    SBOMDocument,
    ScanRun,
    Service,
)
from app.models.notification import InAppNotification
from app.services.settings_service import utcnow
from tests.conftest import DEFAULT_TEST_WS_ID, seed_owner_session


@contextmanager
def _count_queries():
    statements: list[str] = []

    def _on_exec(_conn, _cursor, statement, _params, _ctx, _execmany):
        stripped = (statement or "").lstrip().upper()
        if stripped.startswith(("SELECT", "WITH")):
            statements.append(statement)

    event.listen(Engine, "before_cursor_execute", _on_exec)
    try:
        yield statements
    finally:
        event.remove(Engine, "before_cursor_execute", _on_exec)


def _seed_batch(scale: int) -> None:
    now = utcnow()

    async def _insert():
        factory = get_session_factory()
        async with factory() as db:
            for i in range(scale):
                svc_id = str(uuid4())
                run_id = str(uuid4())
                doc_id = str(uuid4())
                db.add(
                    Service(
                        id=svc_id,
                        workspace_id=DEFAULT_TEST_WS_ID,
                        name=f"svc-n1-{scale}-{i}-{svc_id[:6]}",
                        exposure="internal_prod",
                        criticality="high",
                    )
                )
                db.add(
                    ScanRun(
                        id=run_id,
                        workspace_id=DEFAULT_TEST_WS_ID,
                        service_id=svc_id,
                        provider="jenkins",
                        external_run_id=f"ext-{scale}-{i}-{run_id[:6]}",
                        scanner_name="semgrep",
                        status="completed",
                        gate_decision="PASS" if i % 2 == 0 else "FAIL",
                        blocking_reasons=[] if i % 2 == 0 else ["kev_open"],
                        started_at=now - timedelta(hours=i + 1),
                    )
                )
                for j in range(3):
                    fid = str(uuid4())
                    db.add(
                        Finding(
                            id=fid,
                            workspace_id=DEFAULT_TEST_WS_ID,
                            service_id=svc_id,
                            latest_scan_run_id=run_id,
                            fingerprint=f"fp-{fid}",
                            rule_id=f"rule.{j}",
                            title=f"Finding {i}-{j}",
                            file_path=f"src/f{j}.py",
                            start_line=10 + j,
                            severity="high",
                            cve_id=f"CVE-2026-{1000 + i * 10 + j}",
                            cvss_score=7.5,
                            epss_score=0.5,
                            in_kev=(j == 0),
                            risk_score=75.0,
                            risk_tier="high",
                            priority_band="P1_HIGH",
                            triage_status="open",
                            scanner_name="semgrep",
                            category="sast",
                            first_seen_at=now - timedelta(days=i + 1),
                            last_seen_at=now,
                        )
                    )
                db.add(
                    SBOMDocument(
                        id=doc_id,
                        workspace_id=DEFAULT_TEST_WS_ID,
                        service_id=svc_id,
                        scan_run_id=run_id,
                        format="cyclonedx",
                        spec_version="1.5",
                        artifact_digest=f"sha256:{uuid4().hex}",
                        component_count=3,
                    )
                )
                for c in range(3):
                    db.add(
                        SBOMComponent(
                            id=str(uuid4()),
                            workspace_id=DEFAULT_TEST_WS_ID,
                            service_id=svc_id,
                            sbom_document_id=doc_id,
                            name=f"pkg-{c}",
                            version=f"1.0.{i}",
                            ecosystem="pypi",
                            purl=f"pkg:pypi/pkg-{c}@1.0.{i}",
                            license_expression="MIT",
                        )
                    )
                db.add(
                    ArtifactAttestation(
                        id=str(uuid4()),
                        workspace_id=DEFAULT_TEST_WS_ID,
                        service_id=svc_id,
                        scan_run_id=run_id,
                        image_ref=f"ghcr.io/org/svc-{i}:v1",
                        image_digest=f"sha256:{uuid4().hex}",
                        verification_status="verified",
                    )
                )
                db.add(
                    AuditLog(
                        id=str(uuid4()),
                        workspace_id=DEFAULT_TEST_WS_ID,
                        actor_type="human",
                        actor_email="owner@devsecops.local",
                        action="finding.triaged",
                        resource_type="finding",
                        resource_id=svc_id,
                        metadata_json={"seq": i},
                    )
                )
                db.add(
                    LegalHold(
                        id=str(uuid4()),
                        workspace_id=DEFAULT_TEST_WS_ID,
                        resource_type="service",
                        resource_id=svc_id,
                        reason=f"hold-{i}",
                    )
                )
                db.add(
                    PolicyGate(
                        id=str(uuid4()),
                        workspace_id=DEFAULT_TEST_WS_ID,
                        service_id=svc_id,
                        scan_run_id=run_id,
                        name=f"gate-{i}",
                        decision="PASS",
                    )
                )
                db.add(
                    AutomationRule(
                        id=str(uuid4()),
                        workspace_id=DEFAULT_TEST_WS_ID,
                        name=f"rule-{i}",
                        rule_type="digest",
                        enabled=True,
                        config_json={},
                    )
                )
                db.add(
                    CIConnection(
                        id=str(uuid4()),
                        workspace_id=DEFAULT_TEST_WS_ID,
                        provider="jenkins",
                        display_name=f"ci-{scale}-{i}",
                        base_url="https://ci.example.com",
                        credentials_ciphertext="v1:stub",
                    )
                )
                db.add(
                    InAppNotification(
                        id=str(uuid4()),
                        workspace_id=DEFAULT_TEST_WS_ID,
                        event_type="scan_failed",
                        severity="warning",
                        title=f"Alert {i}",
                        body="detail",
                    )
                )
            await db.commit()

    asyncio.run(_insert())


LIST_ENDPOINT_BUDGETS: list[tuple[str, int]] = [
    ("/api/v1/findings?page_size=50", 3),
    ("/api/v1/services", 4),
    ("/api/v1/scan-runs?page_size=50", 3),
    ("/api/v1/audit-logs?limit=50", 3),
    ("/api/v1/metrics/overview", 10),
    ("/api/v1/sbom/documents?limit=50", 3),
    ("/api/v1/sbom/search?limit=50", 4),
    ("/api/v1/attestations", 3),
    ("/api/v1/policies", 3),
    ("/api/v1/platform/legal-holds", 2),
    ("/api/v1/views", 2),
    ("/api/v1/notifications", 3),
    ("/api/v1/connectors", 3),
    ("/api/v1/automation/rules", 2),
    ("/api/v1/approvals", 2),
    ("/api/v1/evidence/schedules", 2),
    ("/api/v1/mcp-tokens", 2),
    ("/api/v1/notifiers", 2),
    ("/api/v1/trash", 11),
    ("/api/v1/jobs", 2),
    ("/api/v1/roles", 2),
    ("/api/v1/service-accounts", 2),
    ("/api/v1/break-glass", 2),
]


def test_all_list_endpoints_obey_query_budget_and_have_no_n_plus_1():
    cookies = seed_owner_session(auth_mod.auth_store)
    client = TestClient(app)

    # Warm settings row once so lazy get_or_create_workspace_settings doesn't skew first run
    assert client.get("/api/v1/metrics/overview", cookies=cookies).status_code == 200

    _seed_batch(2)
    counts_small: dict[str, int] = {}
    for path, budget in LIST_ENDPOINT_BUDGETS:
        with _count_queries() as stmts:
            resp = client.get(path, cookies=cookies)
        assert resp.status_code == 200, f"{path} failed: {resp.status_code} {resp.text}"
        counts_small[path] = len(stmts)
        assert len(stmts) <= budget, f"{path} ran {len(stmts)} SELECTs > budget {budget} (small seed)"

    # Add 8x more rows (total 10x objects) and assert O(1) query count (no N+1)
    _seed_batch(8)
    for path, budget in LIST_ENDPOINT_BUDGETS:
        with _count_queries() as stmts:
            resp = client.get(path, cookies=cookies)
        assert resp.status_code == 200, f"{path} failed: {resp.status_code} {resp.text}"
        assert len(stmts) <= budget, f"{path} ran {len(stmts)} SELECTs > budget {budget} (large seed)"
        assert len(stmts) == counts_small[path], (
            f"N+1 detected on {path}: small seed ran {counts_small[path]} SELECTs, "
            f"large seed ran {len(stmts)} SELECTs"
        )
