"""Automation rules: auto-triage, archive, retest, digest, and approvals."""

from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.domain import (
    ApprovalRequest,
    AutomationRule,
    Finding,
    PolicyGate,
    ScanRun,
)
from app.services.audit_service import append_audit_log
from app.services.in_app_notification_service import emit_workspace_notification
from app.services.records_service import archive_records

SEVERITY_RANK = {
    "P0_CRITICAL": 4,
    "P1_HIGH": 3,
    "P2_MEDIUM": 2,
    "P3_LOW": 1,
}
RULE_TYPES = ("auto_triage", "auto_archive", "auto_retest", "digest", "approval")


def _rank(value: str | None) -> int:
    return SEVERITY_RANK.get(value or "", 0)


def _interval(rule: AutomationRule) -> timedelta:
    hours = int((rule.config_json or {}).get("interval_hours") or 24)
    if rule.rule_type == "digest" and (rule.config_json or {}).get("cadence") == "weekly":
        hours = 24 * 7
    return timedelta(hours=max(1, min(hours, 24 * 30)))


async def apply_auto_triage(
    db: AsyncSession,
    *,
    workspace_id: str,
    service_id: str,
    findings: list[dict[str, Any]],
    actor_email: str = "automation@system.local",
) -> int:
    """Triage open findings that match an enabled rule. Call after the policy gate is evaluated."""
    rules = (
        await db.execute(
            select(AutomationRule).where(
                AutomationRule.workspace_id == workspace_id,
                AutomationRule.rule_type == "auto_triage",
                AutomationRule.enabled.is_(True),
            )
        )
    ).scalars().all()
    if not rules:
        return 0
    applied = 0
    for item in findings:
        if item.get("status") != "open":
            continue
        for rule in rules:
            cfg = rule.config_json or {}
            min_severity = str(cfg.get("min_severity") or "P0_CRITICAL")
            if _rank(item.get("priority_band")) < _rank(min_severity):
                continue
            if cfg.get("kev_only") and not item.get("is_kev"):
                continue
            finding = (
                await db.execute(
                    select(Finding).where(
                        Finding.workspace_id == workspace_id,
                        Finding.service_id == service_id,
                        Finding.fingerprint == item["fingerprint"],
                    )
                )
            ).scalar_one_or_none()
            if finding is None or finding.triage_status != "open":
                continue
            finding.triage_status = "in_progress"
            finding.triage_reason = f"auto-triage: {rule.name}"[:500]
            finding.updated_at = datetime.now(timezone.utc)
            append_audit_log(
                db,
                workspace_id=workspace_id,
                action="finding.auto_triaged",
                resource_type="finding",
                resource_id=finding.id,
                actor_id=None,
                actor_type="automation",
                actor_email=actor_email,
                metadata={"rule_id": rule.id, "rule": rule.name},
            )
            applied += 1
            break
    return applied


async def _auto_archive(db: AsyncSession, rule: AutomationRule) -> int:
    cfg = rule.config_json or {}
    days = max(1, min(int(cfg.get("days") or 30), 365))
    statuses = ["resolved", "fixed"]
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    rows = (
        await db.execute(
            select(Finding.id).where(
                Finding.workspace_id == rule.workspace_id,
                Finding.deleted_at.is_(None),
                Finding.triage_status.in_(statuses),
                Finding.resolved_at.is_not(None),
                Finding.resolved_at <= cutoff,
            ).limit(500)
        )
    ).scalars().all()
    if not rows:
        return 0
    result = await archive_records(
        db,
        workspace_id=rule.workspace_id,
        record_type="finding",
        ids=list(rows),
        actor_id=None,
        actor_email="automation@system.local",
        reason=f"auto-archive: {rule.name}",
        commit=False,
    )
    return int(result.get("count") or 0)


async def _auto_retest(db: AsyncSession, rule: AutomationRule) -> int:
    cfg = rule.config_json or {}
    days = max(1, min(int(cfg.get("lookback_days") or 7), 90))
    since = datetime.now(timezone.utc) - timedelta(days=days)
    resolved = (
        await db.execute(
            select(Finding.service_id, func.max(Finding.resolved_at))
            .where(
                Finding.workspace_id == rule.workspace_id,
                Finding.deleted_at.is_(None),
                Finding.triage_status.in_(("resolved", "fixed")),
                Finding.resolved_at.is_not(None),
                Finding.resolved_at >= since,
            )
            .group_by(Finding.service_id)
            .limit(10)
        )
    ).all()
    created = 0
    for service_id, resolved_at in resolved:
        latest_scan = (
            await db.execute(
                select(func.max(ScanRun.created_at)).where(
                    ScanRun.workspace_id == rule.workspace_id,
                    ScanRun.service_id == service_id,
                    ScanRun.deleted_at.is_(None),
                )
            )
        ).scalar()
        if latest_scan is not None and latest_scan >= resolved_at:
            continue
        now = datetime.now(timezone.utc)
        run = ScanRun(
            id=str(uuid4()),
            workspace_id=rule.workspace_id,
            service_id=service_id,
            provider="automation",
            external_run_id=f"retest_{uuid4().hex[:10]}",
            scanner_name="all",
            trigger_source="auto_retest",
            branch="main",
            commit_sha="",
            status="queued",
            started_at=now,
            created_at=now,
        )
        db.add(run)
        append_audit_log(
            db,
            workspace_id=rule.workspace_id,
            action="scan_run.auto_retest",
            resource_type="scan_run",
            resource_id=run.id,
            actor_id=None,
            actor_type="automation",
            actor_email="automation@system.local",
            metadata={"service_id": service_id, "rule_id": rule.id},
        )
        created += 1
    return created


async def _digest(db: AsyncSession, rule: AutomationRule) -> int:
    now = datetime.now(timezone.utc)
    since = rule.last_run_at or (now - timedelta(hours=24))
    open_rows = (
        await db.execute(
            select(Finding).where(
                Finding.workspace_id == rule.workspace_id,
                Finding.deleted_at.is_(None),
                Finding.first_seen_at >= since,
            )
        )
    ).scalars().all()
    resolved_count = (
        await db.execute(
            select(func.count(Finding.id)).where(
                Finding.workspace_id == rule.workspace_id,
                Finding.deleted_at.is_(None),
                Finding.resolved_at.is_not(None),
                Finding.resolved_at >= since,
            )
        )
    ).scalar() or 0
    critical = sum(1 for row in open_rows if row.priority_band == "P0_CRITICAL")
    kev = sum(1 for row in open_rows if row.in_kev)
    failed_gates = (
        await db.execute(
            select(func.count(PolicyGate.id)).where(
                PolicyGate.workspace_id == rule.workspace_id,
                PolicyGate.decision == "FAIL",
                PolicyGate.evaluated_at >= since,
            )
        )
    ).scalar() or 0
    await emit_workspace_notification(
        db,
        workspace_id=rule.workspace_id,
        event_type="automation_digest",
        severity="info",
        title=f"Security digest: {rule.name}",
        body=(
            f"{len(open_rows)} new findings, {critical} critical, {kev} KEV, "
            f"{resolved_count} resolved, {failed_gates} failed gates."
        ),
        action_url="/dashboard/findings",
        metadata={"rule_id": rule.id},
    )
    return len(open_rows) + int(resolved_count) + int(failed_gates)


async def run_due_automation(
    db: AsyncSession,
    *,
    workspace_id: str | None = None,
    commit: bool = True,
) -> dict[str, int]:
    now = datetime.now(timezone.utc)
    stmt = select(AutomationRule).where(
        AutomationRule.enabled.is_(True),
        AutomationRule.rule_type.in_(("auto_archive", "auto_retest", "digest")),
    )
    if workspace_id:
        stmt = stmt.where(AutomationRule.workspace_id == workspace_id)
    rules = (await db.execute(stmt)).scalars().all()
    counts: dict[str, int] = {}
    for rule in rules:
        if rule.last_run_at is not None and rule.last_run_at > now - _interval(rule):
            continue
        try:
            if rule.rule_type == "auto_archive":
                counts["auto_archive"] = counts.get("auto_archive", 0) + await _auto_archive(db, rule)
            elif rule.rule_type == "auto_retest":
                counts["auto_retest"] = counts.get("auto_retest", 0) + await _auto_retest(db, rule)
            elif rule.rule_type == "digest":
                counts["digest"] = counts.get("digest", 0) + await _digest(db, rule)
            rule.last_run_at = now
        except Exception:
            # One broken rule must not block the rest of the workspace's automation.
            continue
    if commit:
        await db.commit()
    return counts


async def approval_required(db: AsyncSession, *, workspace_id: str, action: str) -> bool:
    rules = (
        await db.execute(
            select(AutomationRule).where(
                AutomationRule.workspace_id == workspace_id,
                AutomationRule.rule_type == "approval",
                AutomationRule.enabled.is_(True),
            )
        )
    ).scalars().all()
    for rule in rules:
        actions = (rule.config_json or {}).get("actions") or []
        if action in actions:
            return True
    return False


async def consume_approval(
    db: AsyncSession,
    *,
    workspace_id: str,
    approval_id: str,
    action: str,
) -> bool:
    row = await db.get(ApprovalRequest, approval_id)
    if row is None or row.workspace_id != workspace_id or row.action != action:
        return False
    if row.status != "approved":
        return False
    row.status = "used"
    return True
