from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import and_, asc, case, desc, func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.domain import CIBuild, Finding, PolicyGate, RiskScoreSnapshot, ScanRun, Service
from app.parsers.sarif import parse_sarif
from app.services.audit_service import append_audit_log
from app.services.automation_service import apply_auto_triage
from app.services.in_app_notification_service import emit_workspace_notification
from app.services.realtime_service import emit_many, emit_realtime_event
from app.services.policy_gate import evaluate_policy_gate
from app.services.rbvm import compute_risk_score
from app.services.settings_service import get_or_create_workspace_settings, utcnow
from app.services.storage_service import (
    SarifPayloadTooLargeError,
    StorageError,
    archive_sarif_for_run,
)
from app.services.threat_intel_service import enrich_cves_batch

BAND_TO_SEVERITY = {
    "P0_CRITICAL": "critical",
    "P1_HIGH": "high",
    "P2_MEDIUM": "medium",
    "P3_LOW": "low",
}


def _is_postgres(db: AsyncSession) -> bool:
    bind = db.get_bind()
    return bind is not None and bind.dialect.name == "postgresql"


def _normalize_uuid(val: str | None) -> str | None:
    if not val:
        return None
    try:
        return str(UUID(val))
    except ValueError:
        return None


def _compute_sla_due_at(
    first_seen_at: datetime, is_kev: bool, priority_band: str, sla_targets: dict[str, int]
) -> datetime:
    days = int(sla_targets.get("kev", 7) if is_kev else sla_targets.get(priority_band, 30))
    return first_seen_at + timedelta(days=days)


async def _upsert_service(
    db: AsyncSession,
    *,
    workspace_id: str,
    service_name: str,
    exposure: str,
    repo_url: str | None = None,
    ci_connection_id: str | None = None,
) -> Service:
    stmt = select(Service).where(
        Service.workspace_id == workspace_id,
        Service.name == service_name,
    )
    svc = (await db.execute(stmt)).scalar_one_or_none()
    if svc is not None:
        if exposure and svc.exposure != exposure:
            svc.exposure = exposure
        if repo_url:
            svc.repo_url = repo_url
        svc.updated_at = utcnow()
        return svc

    try:
        async with db.begin_nested():
            svc = Service(
                id=str(uuid4()),
                workspace_id=workspace_id,
                name=service_name,
                repo_url=repo_url,
                exposure=exposure or "internal_prod",
                ci_connection_id=_normalize_uuid(ci_connection_id),
                created_at=utcnow(),
                updated_at=utcnow(),
            )
            db.add(svc)
            await db.flush()
            return svc
    except IntegrityError:
        svc = (await db.execute(stmt)).scalar_one()
        if exposure and svc.exposure != exposure:
            svc.exposure = exposure
        if repo_url:
            svc.repo_url = repo_url
        svc.updated_at = utcnow()
        return svc


async def _resolve_matching_ci_build_id(
    db: AsyncSession,
    *,
    workspace_id: str,
    service_id: str,
    ci_connection_id: str | None,
    external_run_id: str,
) -> str | None:
    raw = (external_run_id or "").strip().lstrip("#")
    if raw.lower().startswith("jenkins-"):
        raw = raw[8:]
    if not raw.isdigit():
        return None
    build_num = int(raw)
    stmt = (
        select(CIBuild)
        .where(CIBuild.workspace_id == workspace_id, CIBuild.build_number == build_num)
        .order_by(CIBuild.created_at.desc())
        .limit(10)
    )
    candidates = list((await db.execute(stmt)).scalars().all())
    if not candidates:
        return None
    for row in candidates:
        if row.service_id == service_id and (not ci_connection_id or row.connector_id == ci_connection_id):
            return row.id
    for row in candidates:
        if ci_connection_id and row.connector_id == ci_connection_id:
            return row.id
    for row in candidates:
        if row.service_id == service_id or row.service_id is None:
            return row.id
    return None


async def _find_existing_scan_run(
    db: AsyncSession,
    *,
    workspace_id: str,
    ci_connection_id: str | None,
    external_run_id: str,
    commit_sha: str,
    scanner_name: str,
) -> ScanRun | None:
    ci_cond = (
        ScanRun.ci_connection_id == ci_connection_id
        if ci_connection_id is not None
        else ScanRun.ci_connection_id.is_(None)
    )
    stmt = select(ScanRun).where(
        and_(
            ScanRun.workspace_id == workspace_id,
            ci_cond,
            ScanRun.external_run_id == external_run_id,
            func.coalesce(ScanRun.commit_sha, "") == commit_sha,
            ScanRun.scanner_name == scanner_name,
        )
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def ingest_sarif_run(
    db: AsyncSession,
    *,
    workspace_id: str,
    service_name: str,
    sarif: dict[str, Any],
    exposure: str = "internal_prod",
    repo_url: str | None = None,
    ci_connection_id: str | None = None,
    external_run_id: str | None = None,
    git_sha: str = "",
    branch: str = "main",
    scanner_name: str = "sarif",
    provider: str = "sarif",
    trigger_source: str = "ci_webhook",
    epss_overrides: dict[str, float] | None = None,
    kev_cves: list[str] | None = None,
    actor_id: str | None = None,
    actor_email: str | None = None,
    actor_type: str = "ci",
) -> dict[str, Any]:
    now = utcnow()
    norm_ci_id = _normalize_uuid(ci_connection_id)
    norm_ext_run_id = (external_run_id or f"run_{uuid4().hex[:12]}").strip()
    norm_sha = (git_sha or "").strip().lower()
    norm_scanner = (scanner_name or "sarif").strip().lower()

    # 1. Check 4-tuple idempotency before creating or duplicating anything
    existing_run = await _find_existing_scan_run(
        db,
        workspace_id=workspace_id,
        ci_connection_id=norm_ci_id,
        external_run_id=norm_ext_run_id,
        commit_sha=norm_sha,
        scanner_name=norm_scanner,
    )
    if existing_run is not None:
        return {
            "idempotent_replay": True,
            "scan_run_id": existing_run.id,
            "service_id": existing_run.service_id,
            "finding_count": existing_run.findings_count,
            "sarif_archive_status": existing_run.sarif_archive_status,
            "gate": {
                "decision": existing_run.gate_decision or "PASS",
                "blocking_reasons": list(existing_run.blocking_reasons or []),
                "warnings": [],
            },
            "findings": [],
        }

    ws_settings = await get_or_create_workspace_settings(db, workspace_id, commit=False)
    sla_targets = dict(ws_settings.sla_targets_days or {})

    # 2. Upsert Service
    service = await _upsert_service(
        db,
        workspace_id=workspace_id,
        service_name=service_name,
        exposure=exposure,
        repo_url=repo_url,
        ci_connection_id=norm_ci_id,
    )

    # 3. Parse SARIF & batch-enrich CVEs from threat_intel_cache (1 query, zero N+1)
    parsed = parse_sarif(sarif, service_id=service.id)
    cve_list = [item.cve_id for item in parsed if item.cve_id]
    cached_intel = await enrich_cves_batch(db, cve_list)
    overrides = {k.upper(): float(v) for k, v in (epss_overrides or {}).items()}
    kev_override_set = {c.upper() for c in (kev_cves or [])}

    # 4. Create ScanRun record (link to matching CIBuild if external_run_id matches build_number)
    matched_ci_build_id = await _resolve_matching_ci_build_id(
        db,
        workspace_id=workspace_id,
        service_id=service.id,
        ci_connection_id=norm_ci_id,
        external_run_id=norm_ext_run_id,
    )
    scan_run = ScanRun(
        id=str(uuid4()),
        workspace_id=workspace_id,
        service_id=service.id,
        ci_connection_id=norm_ci_id,
        ci_build_id=matched_ci_build_id,
        provider=provider,
        external_run_id=norm_ext_run_id,
        scanner_name=norm_scanner,
        trigger_source=trigger_source,
        branch=branch,
        commit_sha=norm_sha,
        status="completed",
        findings_count=len(parsed),
        started_at=now,
        completed_at=now,
        created_at=now,
    )
    db.add(scan_run)
    await db.flush()

    # 5. Upsert Findings without EVER resetting first_seen_at
    enriched_for_gate: list[dict[str, Any]] = []
    for item in parsed:
        cve_upper = item.cve_id.upper() if item.cve_id else None
        intel = cached_intel.get(cve_upper, {}) if cve_upper else {}
        epss = overrides.get(cve_upper, float(intel.get("epss_score", 0.0))) if cve_upper else 0.0
        is_kev = bool(
            cve_upper and (cve_upper in kev_override_set or bool(intel.get("in_kev", False)))
        )
        risk = compute_risk_score(item.cvss_score, epss, is_kev, service.exposure)
        sev = BAND_TO_SEVERITY.get(risk.priority_band, "low")
        sla_due = _compute_sla_due_at(now, is_kev, risk.priority_band, sla_targets)

        finding_values = {
            "id": str(uuid4()),
            "workspace_id": workspace_id,
            "service_id": service.id,
            "first_scan_run_id": scan_run.id,
            "latest_scan_run_id": scan_run.id,
            "fingerprint": item.fingerprint,
            "scanner_name": item.tool,
            "category": item.category,
            "rule_id": item.rule_id,
            "title": item.title,
            "file_path": item.file_path,
            "start_line": item.start_line,
            "snippet": item.snippet,
            "severity": sev,
            "cve_id": cve_upper,
            "cwe_id": item.cwe_id,
            "owasp_category": item.owasp_category,
            "cvss_score": risk.cvss_score,
            "epss_score": risk.epss_score,
            "in_kev": risk.is_kev,
            "risk_score": risk.composite_risk_score,
            "risk_tier": sev,
            "priority_band": risk.priority_band,
            "triage_status": "open",
            "first_seen_at": now,
            "last_seen_at": now,
            "sla_due_at": sla_due,
            "created_at": now,
            "updated_at": now,
        }

        insert_fn = pg_insert if _is_postgres(db) else sqlite_insert
        stmt = insert_fn(Finding).values(**finding_values)

        # Preserve false_positive & unexpired risk_accepted; auto-reopen resolved/fixed; NEVER overwrite first_seen_at
        next_status = case(
            (Finding.triage_status.in_(["resolved", "fixed"]), "open"),
            (
                and_(
                    Finding.triage_status == "risk_accepted",
                    Finding.risk_accepted_until.is_not(None),
                    Finding.risk_accepted_until <= now,
                ),
                "open",
            ),
            else_=Finding.triage_status,
        )
        next_resolved_at = case(
            (Finding.triage_status.in_(["resolved", "fixed"]), None),
            else_=Finding.resolved_at,
        )

        upsert_stmt = stmt.on_conflict_do_update(
            index_elements=[Finding.workspace_id, Finding.service_id, Finding.fingerprint],
            set_={
                "latest_scan_run_id": scan_run.id,
                "last_seen_at": now,
                "updated_at": func.now() if _is_postgres(db) else now,
                "cvss_score": risk.cvss_score,
                "epss_score": risk.epss_score,
                "in_kev": risk.is_kev,
                "risk_score": risk.composite_risk_score,
                "risk_tier": sev,
                "priority_band": risk.priority_band,
                "triage_status": next_status,
                "resolved_at": next_resolved_at,
            },
        )
        await db.execute(upsert_stmt)

        # Read back persisted status so PolicyGate respects active false_positive / risk_accepted
        persisted = (
            await db.execute(
                select(
                    Finding.id,
                    Finding.severity,
                    Finding.sla_due_at,
                    Finding.triage_status,
                    Finding.risk_accepted_until,
                    Finding.first_seen_at,
                ).where(
                    Finding.workspace_id == workspace_id,
                    Finding.service_id == service.id,
                    Finding.fingerprint == item.fingerprint,
                )
            )
        ).one()

        first_seen = persisted.first_seen_at
        if first_seen.tzinfo is None:
            first_seen = first_seen.replace(tzinfo=timezone.utc)
        enriched_for_gate.append(
            {
                "id": persisted.id,
                "fingerprint": item.fingerprint,
                "tool": item.tool,
                "category": item.category,
                "rule_id": item.rule_id,
                "title": item.title,
                "file_path": item.file_path,
                "start_line": item.start_line,
                "severity": persisted.severity,
                "cve_id": cve_upper,
                "cwe_id": item.cwe_id,
                "owasp_category": item.owasp_category,
                "cvss_score": risk.cvss_score,
                "epss_score": risk.epss_score,
                "is_kev": risk.is_kev,
                "composite_risk_score": risk.composite_risk_score,
                "priority_band": risk.priority_band,
                "status": persisted.triage_status,
                "triage_expires_at": persisted.risk_accepted_until,
                "sla_due_at": persisted.sla_due_at,
                "is_new": first_seen >= now - timedelta(seconds=30),
            }
        )

    # 6. Persist RiskScoreSnapshot
    open_items = [f for f in enriched_for_gate if f["status"] in {"open", "in_progress"}]
    max_score = max((f["composite_risk_score"] for f in open_items), default=0.0)
    db.add(
        RiskScoreSnapshot(
            id=str(uuid4()),
            workspace_id=workspace_id,
            service_id=service.id,
            score=max_score,
            open_critical=sum(1 for f in open_items if f["priority_band"] == "P0_CRITICAL"),
            open_high=sum(1 for f in open_items if f["priority_band"] == "P1_HIGH"),
            open_medium=sum(1 for f in open_items if f["priority_band"] == "P2_MEDIUM"),
            open_low=sum(1 for f in open_items if f["priority_band"] == "P3_LOW"),
            open_kev=sum(1 for f in open_items if f["is_kev"]),
            computed_at=now,
        )
    )

    # 7. Evaluate PolicyGate using DB workspace policy (fail-closed default)
    policy_stmt = (
        select(PolicyGate)
        .where(
            PolicyGate.workspace_id == workspace_id,
            PolicyGate.scan_run_id.is_(None),
            PolicyGate.enabled.is_(True),
        )
        .order_by(desc(PolicyGate.evaluated_at))
        .limit(1)
    )
    policy_def = (await db.execute(policy_stmt)).scalar_one_or_none()
    fail_closed = policy_def.fail_closed if policy_def is not None else True
    epss_threshold = (
        float(policy_def.rules_json.get("epss_block_threshold", 0.7))
        if policy_def and isinstance(policy_def.rules_json, dict)
        else 0.7
    )

    gate = evaluate_policy_gate(
        enriched_for_gate,
        exposure=service.exposure,
        fail_closed=fail_closed,
        epss_block_threshold=epss_threshold,
    )
    scan_run.gate_decision = gate.decision
    scan_run.blocking_reasons = list(gate.blocking_reasons)

    db.add(
        PolicyGate(
            id=str(uuid4()),
            workspace_id=workspace_id,
            service_id=service.id,
            scan_run_id=scan_run.id,
            decision={"PASS": "pass", "WARN": "warn", "FAIL": "block"}.get(gate.decision, "pass"),
            blocking_findings_count=len(gate.blocking_reasons),
            reasons=list(gate.blocking_reasons),
            fail_closed=fail_closed,
            evaluated_at=now,
        )
    )

    # 7b. Apply auto-triage rules after the policy gate verdict has been computed.
    await apply_auto_triage(
        db,
        workspace_id=workspace_id,
        service_id=service.id,
        findings=[item for item in enriched_for_gate if item.get("is_new")],
        actor_email=actor_email or "automation@system.local",
    )

    # 8. Archive raw SARIF (.sarif.gz) to private InsForge Storage (resilient: never fails gate verdict)
    archive_error_sanitized: str | None = None
    try:
        meta = await archive_sarif_for_run(
            workspace_id=workspace_id,
            service_id=service.id,
            scan_run_id=scan_run.id,
            scanner_name=norm_scanner,
            sarif=sarif,
        )
        scan_run.sarif_storage_bucket = meta.bucket
        scan_run.sarif_storage_key = meta.key
        scan_run.sarif_artifact_key = meta.key
        scan_run.sarif_sha256 = meta.sha256
        scan_run.sarif_size_bytes = meta.size_bytes
        scan_run.sarif_archive_status = "archived"
        scan_run.sarif_archived_at = utcnow()
    except (StorageError, SarifPayloadTooLargeError) as exc:
        scan_run.sarif_archive_status = "failed"
        archive_error_sanitized = str(exc)[:200]
    except Exception:
        scan_run.sarif_archive_status = "failed"
        archive_error_sanitized = "SARIF archive upload failed"
    scan_run.updated_at = utcnow()

    # 9. Append audit log & commit atomically
    audit_meta: dict[str, Any] = {
        "service_id": service.id,
        "external_run_id": norm_ext_run_id,
        "scanner_name": norm_scanner,
        "findings_count": len(enriched_for_gate),
        "gate_decision": gate.decision,
        "sarif_archive_status": scan_run.sarif_archive_status,
    }
    if archive_error_sanitized:
        audit_meta["sarif_archive_error"] = archive_error_sanitized

    append_audit_log(
        db,
        workspace_id=workspace_id,
        action="scan_run.ingested",
        resource_type="scan_run",
        resource_id=scan_run.id,
        actor_id=actor_id,
        actor_type=actor_type,
        actor_email=actor_email,
        metadata=audit_meta,
    )
    run_payload = {
        "id": scan_run.id,
        "service_id": service.id,
        "service_name": service.name,
        "ci_build_id": scan_run.ci_build_id,
        "scanner_name": norm_scanner,
        "external_run_id": norm_ext_run_id,
        "git_sha": norm_sha,
        "branch": branch,
        "status": scan_run.status,
        "gate_decision": gate.decision,
        "findings_count": len(enriched_for_gate),
        "sarif_archive_status": scan_run.sarif_archive_status,
    }
    rt_events: list[dict[str, Any]] = [
        {
            "workspace_id": workspace_id,
            "event_type": "scan_run.created",
            "resource_type": "scan_run",
            "resource_id": scan_run.id,
            "payload": run_payload,
        },
        {
            "workspace_id": workspace_id,
            "event_type": "scan_run.completed",
            "resource_type": "scan_run",
            "resource_id": scan_run.id,
            "payload": run_payload,
        },
    ]
    for item in enriched_for_gate[:50]:
        sla_due = item.get("sla_due_at")
        if isinstance(sla_due, datetime) and sla_due.tzinfo is None:
            sla_due = sla_due.replace(tzinfo=timezone.utc)
        sla_overdue = bool(
            isinstance(sla_due, datetime) and item.get("status") in {"open", "in_progress"} and sla_due < now
        )
        rt_events.append(
            {
                "workspace_id": workspace_id,
                "event_type": "finding.created" if item.get("is_new") else "finding.updated",
                "resource_type": "finding",
                "resource_id": item["id"],
                "payload": {
                    "id": item["id"],
                    "service_id": service.id,
                    "severity": item["severity"],
                    "status": item["status"],
                    "risk_score": round(float(item["composite_risk_score"]), 2),
                    "is_kev": bool(item.get("is_kev")),
                    "sla_overdue": sla_overdue,
                },
            }
        )
    rt_events.append(
        {
            "workspace_id": workspace_id,
            "event_type": "overview.changed",
            "resource_type": "overview",
            "resource_id": scan_run.id,
            "payload": {
                "reason": "scan_completed",
                "service_id": service.id,
                "scan_run_id": scan_run.id,
                "findings_count": len(enriched_for_gate),
                "gate_decision": gate.decision,
            },
        }
    )
    await emit_many(db, rt_events)
    await db.commit()

    kev_count = sum(1 for f in enriched_for_gate if f.get("is_kev"))
    if gate.decision == "FAIL":
        await emit_workspace_notification(
            db,
            workspace_id=workspace_id,
            event_type="policy_gate_failed",
            severity="critical",
            title=f"Policy Gate Blocked: {service.name}",
            body=f"{norm_scanner} scan on {branch} blocked release ({len(gate.blocking_reasons)} blocking rule(s)).",
            action_url=f"/dashboard/scan-runs?run_id={scan_run.id}",
            actor_user_id=actor_id,
            metadata={"scan_run_id": scan_run.id, "service_id": service.id, "scanner": norm_scanner},
            commit=True,
        )
    elif kev_count > 0:
        await emit_workspace_notification(
            db,
            workspace_id=workspace_id,
            event_type="kev_detected",
            severity="high",
            title=f"{kev_count} Exploited Vulnerability Detected in {service.name}",
            body=f"{norm_scanner} scan on {branch} detected CISA KEV finding(s) requiring priority remediation.",
            action_url="/dashboard/findings?status=open&kev_only=true",
            actor_user_id=actor_id,
            metadata={"scan_run_id": scan_run.id, "service_id": service.id, "kev_count": kev_count},
            commit=True,
        )
    else:
        await emit_workspace_notification(
            db,
            workspace_id=workspace_id,
            event_type="scan_completed",
            severity="warning" if gate.decision == "WARN" else "info",
            title=f"Scan Completed: {service.name} ({gate.decision})",
            body=f"{norm_scanner} evaluated {len(enriched_for_gate)} finding(s) on {branch}.",
            action_url=f"/dashboard/scan-runs?run_id={scan_run.id}",
            actor_user_id=actor_id,
            metadata={"scan_run_id": scan_run.id, "service_id": service.id, "decision": gate.decision},
            commit=True,
        )

    return {
        "idempotent_replay": False,
        "scan_run_id": scan_run.id,
        "service_id": service.id,
        "finding_count": len(enriched_for_gate),
        "sarif_archive_status": scan_run.sarif_archive_status,
        "sarif_sha256": scan_run.sarif_sha256,
        "sarif_size_bytes": scan_run.sarif_size_bytes,
        "gate": {
            "decision": gate.decision,
            "blocking_reasons": gate.blocking_reasons,
            "warnings": gate.warnings,
        },
        "findings": enriched_for_gate,
    }


async def list_scan_runs(
    db: AsyncSession,
    workspace_id: str,
    *,
    page: int = 1,
    page_size: int = 50,
    service_id: str | None = None,
    gate_decision: str | None = None,
    status: str | None = None,
    q: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    sort: str = "newest",
) -> dict[str, Any]:
    """Filtered, paged scan runs. The dashboard used to show the newest 50 with no way to ask
    "which FAILs did service X have last week", which is the first question anyone asks."""
    conditions = [
        ScanRun.workspace_id == workspace_id,
        ScanRun.deleted_at.is_(None),
        Service.deleted_at.is_(None),
    ]
    if service_id:
        conditions.append(ScanRun.service_id == service_id)
    if gate_decision:
        conditions.append(ScanRun.gate_decision == gate_decision.upper())
    if status:
        conditions.append(ScanRun.status == status)
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        conditions.append(
            or_(
                ScanRun.scanner_name.ilike(pattern),
                ScanRun.branch.ilike(pattern),
                ScanRun.commit_sha.ilike(pattern),
                ScanRun.external_run_id.ilike(pattern),
                Service.name.ilike(pattern),
            )
        )
    if date_from is not None:
        conditions.append(ScanRun.created_at >= date_from)
    if date_to is not None:
        conditions.append(ScanRun.created_at <= date_to)

    key = (sort or "newest").lower()
    if key == "oldest":
        order = [asc(ScanRun.created_at)]
    elif key == "gate":
        order = [asc(ScanRun.gate_decision), desc(ScanRun.created_at)]
    else:
        order = [desc(ScanRun.created_at)]

    total = int(
        (
            await db.execute(
                select(func.count(ScanRun.id))
                .join(Service, Service.id == ScanRun.service_id)
                .where(*conditions)
            )
        ).scalar()
        or 0
    )

    stmt = (
        select(ScanRun, Service.name.label("service_name"))
        .join(Service, Service.id == ScanRun.service_id)
        .where(*conditions)
        .order_by(*order)
        .offset(max(page - 1, 0) * page_size)
        .limit(min(page_size, 200))
    )
    rows = (await db.execute(stmt)).all()
    return {
        "items": [
            {
                "id": run.id,
                "service_id": run.service_id,
                "service_name": svc_name,
                "ci_build_id": run.ci_build_id,
                "provider": run.provider,
                "external_run_id": run.external_run_id,
                "scanner_name": run.scanner_name,
                "branch": run.branch,
                "git_sha": run.commit_sha or "",
                "status": run.status,
                "gate_decision": run.gate_decision,
                "findings_count": run.findings_count,
                "sarif_archive_status": run.sarif_archive_status,
                "sarif_size_bytes": run.sarif_size_bytes,
                "sarif_sha256": run.sarif_sha256,
                "started_at": run.started_at.isoformat() if run.started_at else None,
                "updated_at": run.updated_at.isoformat() if run.updated_at else None,
            }
            for run, svc_name in rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


async def trigger_scan_run(
    db: AsyncSession,
    *,
    workspace_id: str,
    service_id: str,
    branch: str,
    actor_id: str | None,
    actor_email: str | None,
) -> dict[str, Any]:
    now = utcnow()
    svc = (
        await db.execute(
            select(Service).where(Service.workspace_id == workspace_id, Service.id == service_id)
        )
    ).scalar_one_or_none()
    if svc is None:
        svc = await _upsert_service(db, workspace_id=workspace_id, service_name=service_id, exposure="internal_prod")

    run = ScanRun(
        id=str(uuid4()),
        workspace_id=workspace_id,
        service_id=svc.id,
        provider="manual",
        external_run_id=f"manual_{uuid4().hex[:10]}",
        scanner_name="all",
        trigger_source="manual_ui",
        branch=branch,
        commit_sha="",
        status="queued",
        started_at=now,
        created_at=now,
    )
    db.add(run)
    append_audit_log(
        db,
        workspace_id=workspace_id,
        action="scan_run.triggered",
        resource_type="scan_run",
        resource_id=run.id,
        actor_id=actor_id,
        actor_email=actor_email,
        metadata={"service_id": svc.id, "branch": branch},
    )
    await emit_realtime_event(
        db,
        workspace_id=workspace_id,
        event_type="scan_run.created",
        resource_type="scan_run",
        resource_id=run.id,
        payload={
            "id": run.id,
            "service_id": svc.id,
            "service_name": svc.name,
            "scanner_name": run.scanner_name,
            "external_run_id": run.external_run_id,
            "git_sha": "",
            "branch": branch,
            "status": run.status,
            "gate_decision": None,
            "findings_count": 0,
            "sarif_archive_status": "pending",
        },
    )
    await db.commit()
    return {
        "run_id": run.id,
        "service_id": svc.id,
        "branch": branch,
        "status": run.status,
        "triggered_at": now.isoformat(),
    }
