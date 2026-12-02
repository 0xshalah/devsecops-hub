"""Seed the SQLite database that the FastAPI app is bound to during tests.

``tests/conftest.py`` swaps the application engine for a per-test in-memory
SQLite database via ``set_engine_override``.  ``get_session_factory()`` returns
that engine's session factory, so rows written through these helpers are the
exact rows the HTTP handlers read back.

Every ``Uuid(as_uuid=False)`` column (workspace_id, service_id, finding id,
scan run id, ...) is parsed back into a ``uuid.UUID`` on read, so only real
UUID strings may be stored there.  Use :func:`make_id` for deterministic ids.
"""

from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Any, AsyncIterator
from uuid import NAMESPACE_DNS, uuid5

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session_factory
from app.models.domain import (
    CIConnection,
    Finding,
    NotificationChannel,
    ScanRun,
    Service,
    Workspace,
    WorkspaceMembership,
)
# Reuse the production encryptor so the AAD binding (workspace + "notifier:<id>")
# stays in sync with _decrypt_config() in the notifier service.
from app.services.notification_service import _encrypt_config
from app.services.settings_service import get_credential_cipher

BAND_TO_SEVERITY = {
    "P0_CRITICAL": "critical",
    "P1_HIGH": "high",
    "P2_MEDIUM": "medium",
    "P3_LOW": "low",
}

# Deterministic ids used by the DB-backed regression suites.
FND_001 = str(uuid5(NAMESPACE_DNS, "devsecops-hub.test.finding.fnd_001"))
FND_002 = str(uuid5(NAMESPACE_DNS, "devsecops-hub.test.finding.fnd_002"))


def make_id(label: str) -> str:
    return str(uuid5(NAMESPACE_DNS, f"devsecops-hub.test.{label}"))


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def days_ago(days: float, now: datetime | None = None) -> datetime:
    return (now or utcnow()) - timedelta(days=days)


@asynccontextmanager
async def db() -> AsyncIterator[AsyncSession]:
    """Session bound to the same engine the FastAPI app uses under test."""
    factory = get_session_factory()
    async with factory() as session:
        yield session


async def seed_workspace(
    session: AsyncSession,
    workspace_id: str,
    *,
    name: str | None = None,
    slug: str | None = None,
    mode: str = "personal",
) -> str:
    if await session.get(Workspace, workspace_id) is None:
        session.add(
            Workspace(
                id=workspace_id,
                name=name or f"Workspace {workspace_id[:8]}",
                slug=slug or f"ws-{workspace_id[:8]}",
                mode=mode,
            )
        )
        await session.flush()
    return workspace_id


async def seed_membership(
    session: AsyncSession, workspace_id: str, user_id: str, role: str
) -> WorkspaceMembership:
    existing = (
        await session.execute(
            select(WorkspaceMembership).where(
                WorkspaceMembership.workspace_id == workspace_id,
                WorkspaceMembership.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing
    mem = WorkspaceMembership(
        id=make_id(f"membership.{workspace_id}.{user_id}"),
        workspace_id=workspace_id,
        user_id=user_id,
        role=role,
    )
    session.add(mem)
    await session.flush()
    return mem


async def ensure_service(
    session: AsyncSession,
    workspace_id: str,
    *,
    service_id: str | None = None,
    name: str = "tollgate-api",
    exposure: str = "internet_facing_prod",
) -> Service:
    svc_id = service_id or make_id(f"service.{workspace_id}.{name}")
    svc = await session.get(Service, svc_id)
    if svc is None:
        svc = Service(
            id=svc_id,
            workspace_id=workspace_id,
            name=name,
            exposure=exposure,
            default_branch="main",
            created_at=utcnow(),
            updated_at=utcnow(),
        )
        session.add(svc)
        await session.flush()
    return svc


async def seed_finding(
    session: AsyncSession,
    workspace_id: str,
    *,
    finding_id: str,
    service_id: str | None = None,
    service_name: str = "tollgate-api",
    exposure: str = "internet_facing_prod",
    scanner_name: str = "trivy",
    category: str = "sca",
    rule_id: str | None = None,
    title: str = "Dependency vulnerability",
    file_path: str = "backend/requirements.txt",
    start_line: int = 14,
    cve_id: str | None = None,
    cwe_id: str | None = None,
    owasp_category: str | None = None,
    cvss_score: float = 8.0,
    epss_score: float = 0.5,
    in_kev: bool = False,
    risk_score: float = 80.0,
    priority_band: str = "P0_CRITICAL",
    triage_status: str = "open",
    triage_reason: str | None = None,
    first_seen_at: datetime | None = None,
    last_seen_at: datetime | None = None,
    sla_due_at: datetime | None = None,
    resolved_at: datetime | None = None,
    risk_accepted_until: datetime | None = None,
    fingerprint: str | None = None,
) -> Finding:
    svc = await ensure_service(
        session, workspace_id, service_id=service_id, name=service_name, exposure=exposure
    )
    now = utcnow()
    first_seen = first_seen_at or days_ago(1, now)
    last_seen = last_seen_at or now
    severity = BAND_TO_SEVERITY.get(priority_band, "low")
    finding = Finding(
        id=finding_id,
        workspace_id=workspace_id,
        service_id=svc.id,
        fingerprint=fingerprint or f"fp-{finding_id}",
        scanner_name=scanner_name,
        category=category,
        rule_id=rule_id or (cve_id or "rule-1"),
        title=title,
        description=title,
        file_path=file_path,
        start_line=start_line,
        snippet="",
        remediation_hint="Upgrade the affected component",
        severity=severity,
        cve_id=cve_id,
        cwe_id=cwe_id,
        owasp_category=owasp_category,
        cvss_score=cvss_score,
        epss_score=epss_score,
        in_kev=in_kev,
        risk_score=risk_score,
        risk_tier=severity,
        priority_band=priority_band,
        triage_status=triage_status,
        triage_reason=triage_reason,
        risk_accepted_until=risk_accepted_until,
        first_seen_at=first_seen,
        last_seen_at=last_seen,
        sla_due_at=sla_due_at,
        resolved_at=resolved_at,
        created_at=first_seen,
        updated_at=last_seen,
    )
    session.add(finding)
    await session.flush()
    return finding


async def seed_findings(session: AsyncSession, workspace_id: str, rows: list[dict[str, Any]]) -> list[Finding]:
    return [await seed_finding(session, workspace_id, **row) for row in rows]


async def seed_scan_run(
    session: AsyncSession,
    workspace_id: str,
    *,
    run_id: str,
    service_id: str | None = None,
    service_name: str = "tollgate-api",
    exposure: str = "internet_facing_prod",
    gate_decision: str = "PASS",
    blocking_reasons: list[str] | None = None,
    commit_sha: str = "abc123",
    branch: str = "main",
    scanner_name: str = "trivy",
    started_at: datetime | None = None,
) -> ScanRun:
    svc = await ensure_service(
        session, workspace_id, service_id=service_id, name=service_name, exposure=exposure
    )
    started = started_at or utcnow()
    run = ScanRun(
        id=run_id,
        workspace_id=workspace_id,
        service_id=svc.id,
        provider="github",
        external_run_id=f"ext-{run_id[:8]}",
        scanner_name=scanner_name,
        trigger_source="ci_webhook",
        branch=branch,
        commit_sha=commit_sha,
        status="completed",
        gate_decision=gate_decision,
        blocking_reasons=list(blocking_reasons or []),
        findings_count=1,
        started_at=started,
        completed_at=started,
        created_at=started,
        updated_at=started,
    )
    session.add(run)
    await session.flush()
    return run


async def seed_connector(
    session: AsyncSession,
    workspace_id: str,
    *,
    connector_id: str,
    provider: str = "jenkins",
    name: str = "Jenkins A",
    base_url: str = "https://ci-a.local",
    api_token: str = "connector-token-value",
    environment: str = "cloud",
    priority: int = 100,
    is_default: bool = False,
    timeout_seconds: int = 10,
) -> CIConnection:
    ciphertext = get_credential_cipher().encrypt(
        api_token, workspace_id=workspace_id, connector_id=connector_id
    )
    now = utcnow()
    row = CIConnection(
        id=connector_id,
        workspace_id=workspace_id,
        provider=provider,
        display_name=name,
        base_url=base_url,
        credentials_ciphertext=ciphertext,
        environment=environment,
        priority=priority,
        is_default=is_default,
        timeout_seconds=timeout_seconds,
        last_health_status="unknown",
        created_at=now,
        updated_at=now,
    )
    session.add(row)
    await session.flush()
    return row


async def seed_service(
    session: AsyncSession,
    workspace_id: str,
    *,
    service_id: str,
    name: str = "payments-api",
    exposure: str = "internal_prod",
) -> Service:
    existing = (
        await session.execute(
            select(Service).where(Service.workspace_id == workspace_id, Service.name == name)
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing
    row = Service(
        id=service_id,
        workspace_id=workspace_id,
        name=name,
        exposure=exposure,
        default_branch="main",
    )
    session.add(row)
    await session.flush()
    return row


async def seed_notification_channel(
    session: AsyncSession,
    workspace_id: str,
    *,
    channel_id: str,
    provider: str = "slack",
    name: str = "Sec Alerts",
    config: dict[str, Any] | None = None,
    routing_rules: dict[str, Any] | None = None,
) -> NotificationChannel:
    cfg = config or {"webhook_url": "https://hooks.slack.com/services/T000/B000/XXXX"}
    now = utcnow()
    row = NotificationChannel(
        id=channel_id,
        workspace_id=workspace_id,
        provider=provider,
        name=name,
        is_enabled=True,
        encrypted_config=_encrypt_config(workspace_id, channel_id, cfg),
        routing_rules=routing_rules
        or {
            "on_policy_fail": True,
            "on_kev_detected": True,
            "on_sla_breach": False,
            "min_severity": "high",
            "cooldown_minutes": 15,
        },
        created_at=now,
        updated_at=now,
    )
    session.add(row)
    await session.flush()
    return row


async def seed_realistic_findings(
    session: AsyncSession, workspace_id: str, *, now: datetime | None = None
) -> list[Finding]:
    """Six mixed findings: 2 KEV, several SLA-overdue, one risk-accepted.

    Mirrors the old in-memory ``seed_realistic_findings`` fixture: at least five
    findings, at least two KEV, at least one overdue, and exactly one match for
    ``CVE-2026-48710`` + scanner ``trivy``.
    """
    current = now or utcnow()
    rows: list[dict[str, Any]] = [
        dict(
            finding_id=FND_001,
            priority_band="P0_CRITICAL",
            in_kev=True,
            risk_score=95.0,
            cvss_score=9.8,
            epss_score=0.94,
            cve_id="CVE-2026-1111",
            rule_id="CVE-2026-1111",
            title="Remote code execution in request parser",
            triage_status="open",
            first_seen_at=days_ago(3, current),
            last_seen_at=current,
            sla_due_at=days_ago(1, current),
        ),
        dict(
            finding_id=FND_002,
            service_name="tollgate-api",
            scanner_name="semgrep",
            category="sast",
            priority_band="P1_HIGH",
            risk_score=70.0,
            cvss_score=7.5,
            epss_score=0.4,
            cwe_id="CWE-918",
            rule_id="python.lang.security.ssrf",
            title="SSRF in outbound fetch helper",
            file_path="app/core/http.py",
            start_line=42,
            triage_status="open",
            first_seen_at=days_ago(10, current),
            last_seen_at=current,
            sla_due_at=days_ago(4, current),
        ),
        dict(
            finding_id=make_id("finding.fnd_003"),
            scanner_name="semgrep",
            category="sast",
            priority_band="P2_MEDIUM",
            risk_score=50.0,
            cvss_score=5.3,
            epss_score=0.12,
            title="Weak TLS configuration",
            file_path="app/core/tls.py",
            triage_status="in_progress",
            first_seen_at=days_ago(20, current),
            last_seen_at=current,
            sla_due_at=current + timedelta(days=10),
        ),
        dict(
            finding_id=make_id("finding.fnd_004"),
            priority_band="P0_CRITICAL",
            in_kev=True,
            risk_score=88.0,
            cvss_score=9.1,
            epss_score=0.8,
            cve_id="CVE-2026-3333",
            rule_id="CVE-2026-3333",
            title="Authentication bypass in admin gateway",
            triage_status="open",
            first_seen_at=days_ago(5, current),
            last_seen_at=current,
            sla_due_at=days_ago(2, current),
        ),
        dict(
            finding_id=make_id("finding.fnd_005"),
            priority_band="P1_HIGH",
            risk_score=20.0,
            cvss_score=6.1,
            epss_score=0.05,
            cve_id="CVE-2025-9999",
            rule_id="CVE-2025-9999",
            title="Outdated crypto library",
            triage_status="risk_accepted",
            triage_reason="Compensating control in WAF",
            risk_accepted_until=current + timedelta(days=10),
            first_seen_at=days_ago(25, current),
            last_seen_at=current,
            sla_due_at=days_ago(11, current),
        ),
        dict(
            finding_id=make_id("finding.fnd_006"),
            priority_band="P3_LOW",
            scanner_name="trivy",
            category="sca",
            risk_score=30.0,
            cvss_score=3.1,
            epss_score=0.01,
            cve_id="CVE-2026-48710",
            rule_id="CVE-2026-48710",
            title="Low severity dependency pin drift",
            file_path="backend/requirements.txt",
            triage_status="open",
            first_seen_at=days_ago(40, current),
            last_seen_at=current,
            sla_due_at=days_ago(30, current),
        ),
    ]
    return await seed_findings(session, workspace_id, rows)
