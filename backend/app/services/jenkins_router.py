"""Ordered Jenkins target selection and failover orchestration.

The resolver answers one question: which Jenkins controllers should this workspace try, in which
order? Explicit connector, service binding, workspace default, then priority and health. The trigger
loop is intentionally conservative: a timeout after the request was sent stops the chain with
`unknown`, because retrying could start the same build twice.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.domain import CIBuild, CIBuildTrigger, CIConnection, ServiceCITarget
from app.services.audit_service import append_audit_log
from app.services.connectors_service import (
    AttemptResult,
    attempt_jenkins_trigger,
    resolve_effective_allowlist,
)
from app.services.jenkins_builds import parse_queue_id
from app.services.realtime_service import emit_realtime_event
from app.services.settings_service import get_or_create_workspace_settings, utcnow

HEALTH_STALE_SECONDS = 300
SKIPPED_HEALTH = {"auth_error", "unreachable"}


@dataclass
class JenkinsTarget:
    connector: CIConnection
    job_name: str
    source: str
    eligible: bool = True
    reason: str | None = None
    bound_service_id: str | None = None


def _job_for(row: CIConnection, requested_job: str | None, binding_job: str | None = None) -> str:
    config = dict(row.config_json or {})
    return (
        (requested_job or "").strip()
        or (binding_job or "").strip()
        or str(config.get("job_name") or "").strip()
        or (row.display_name or "").strip()
    )


def _health_is_stale(row: CIConnection, now: datetime) -> bool:
    checked = row.last_health_checked_at
    if checked is None:
        return False
    if checked.tzinfo is None:
        checked = checked.replace(tzinfo=now.tzinfo)
    return now - checked > timedelta(seconds=HEALTH_STALE_SECONDS)


def _health_eligible(row: CIConnection, now: datetime) -> tuple[bool, str | None]:
    if _health_is_stale(row, now):
        return True, None
    if row.last_health_status in SKIPPED_HEALTH:
        return False, f"skipped: last health is {row.last_health_status}"
    if row.last_health_status == "degraded":
        return True, "degraded: tried after healthy targets"
    return True, None


async def list_jenkins_targets(
    db: AsyncSession,
    *,
    workspace_id: str,
    service_id: str | None = None,
    connector_id: str | None = None,
    job_name: str | None = None,
    force: bool = False,
) -> list[JenkinsTarget]:
    """Return every candidate with its eligibility, in the order the router would try it.

    With a service binding, only bound connectors are returned: failing over to an unrelated
    controller that happens to share the job name could build the wrong thing. If all bindings are
    gone or inactive, the workspace default chain applies again.
    """
    now = utcnow()
    rows = list(
        (
            await db.execute(
                select(CIConnection).where(
                    CIConnection.workspace_id == workspace_id,
                    CIConnection.provider == "jenkins",
                    CIConnection.deleted_at.is_(None),
                )
            )
        )
        .scalars()
        .all()
    )
    by_id = {row.id: row for row in rows}

    if connector_id:
        row = by_id.get(connector_id)
        if row is None:
            return []
        target = JenkinsTarget(
            connector=row,
            job_name=_job_for(row, job_name),
            source="explicit",
            eligible=row.is_active,
            reason=None if row.is_active else "inactive connector",
        )
        if not target.job_name:
            target.eligible, target.reason = False, "no job name configured"
        return [target]

    targets: list[JenkinsTarget] = []
    if service_id:
        bindings = list(
            (
                await db.execute(
                    select(ServiceCITarget)
                    .where(
                        ServiceCITarget.workspace_id == workspace_id,
                        ServiceCITarget.service_id == service_id,
                    )
                    .order_by(ServiceCITarget.priority.asc(), ServiceCITarget.created_at.asc())
                )
            )
            .scalars()
            .all()
        )
        for binding in bindings:
            row = by_id.get(binding.connector_id)
            if row is None:
                continue
            target = JenkinsTarget(
                connector=row,
                job_name=_job_for(row, job_name, binding.job_name),
                source="service_binding",
                bound_service_id=service_id,
            )
            targets.append(target)
        if targets:
            for target in targets:
                if not target.job_name:
                    target.eligible, target.reason = False, "no job name configured"
                elif not target.connector.is_active:
                    target.eligible, target.reason = False, "inactive connector"
            return targets

    ordered = sorted(
        rows,
        key=lambda row: (
            0 if row.is_default else 1,
            row.priority,
            row.created_at or now,
        ),
    )
    for row in ordered:
        target = JenkinsTarget(
            connector=row,
            job_name=_job_for(row, job_name),
            source="default" if row.is_default else "priority",
            eligible=row.is_active,
            reason=None if row.is_active else "inactive connector",
        )
        if not target.job_name:
            target.eligible, target.reason = False, "no job name configured"
        targets.append(target)

    if force:
        return targets
    filtered = [target for target in targets if target.eligible]
    for target in filtered:
        ok, reason = _health_eligible(target.connector, now)
        if not ok:
            target.eligible, target.reason = False, reason
    eligible = [target for target in filtered if target.eligible]
    if not eligible:
        # Never leave the caller with zero options just because every probe is stale-bad.
        return filtered
    return filtered


async def resolve_jenkins_targets(
    db: AsyncSession,
    *,
    workspace_id: str,
    service_id: str | None = None,
    connector_id: str | None = None,
    job_name: str | None = None,
    force: bool = False,
) -> list[JenkinsTarget]:
    return await list_jenkins_targets(
        db,
        workspace_id=workspace_id,
        service_id=service_id,
        connector_id=connector_id,
        job_name=job_name,
        force=force,
    )


def target_payload(target: JenkinsTarget) -> dict[str, Any]:
    row = target.connector
    return {
        "connector_id": row.id,
        "name": row.display_name,
        "environment": row.environment,
        "priority": row.priority,
        "is_default": row.is_default,
        "health": row.last_health_status,
        "last_health_checked_at": row.last_health_checked_at,
        "job_name": target.job_name,
        "bound_service_id": target.bound_service_id,
        "source": target.source,
        "eligible": target.eligible,
        "reason": target.reason,
    }


def _attempt_payload(target: JenkinsTarget, result: AttemptResult) -> dict[str, Any]:
    return {
        "connector_id": target.connector.id,
        "name": target.connector.display_name,
        "environment": target.connector.environment,
        "source": target.source,
        "status": result.status,
        "http_status": result.http_status,
        "queue_url": result.queue_url,
        "error": result.error,
    }


async def trigger_jenkins(
    db: AsyncSession,
    *,
    workspace_id: str,
    service_id: str | None,
    connector_id: str | None,
    job_name: str | None,
    parameters: dict[str, str] | None,
    force: bool,
    actor_id: str | None,
    actor_email: str | None,
) -> dict[str, Any]:
    targets = await list_jenkins_targets(
        db,
        workspace_id=workspace_id,
        service_id=service_id,
        connector_id=connector_id,
        job_name=job_name,
        force=force,
    )
    eligible = [target for target in targets if target.eligible]
    ws_settings = await get_or_create_workspace_settings(db, workspace_id, commit=False)
    allowlist = resolve_effective_allowlist(ws_settings.allow_private_connector_hosts)

    attempts: list[dict[str, Any]] = []
    status = "failed"
    chosen: JenkinsTarget | None = None
    queue_url: str | None = None

    for target in eligible:
        timeout = float(target.connector.timeout_seconds or 10)
        result = await attempt_jenkins_trigger(
            target.connector,
            target.job_name,
            allowlist=allowlist,
            timeout_seconds=timeout,
            parameters=parameters,
        )
        attempts.append(_attempt_payload(target, result))
        if result.status == "queued":
            status, chosen, queue_url = "queued", target, result.queue_url
            break
        if result.status == "unknown":
            status = "unknown"
            break

    trigger = CIBuildTrigger(
        workspace_id=workspace_id,
        service_id=service_id,
        connector_id=chosen.connector.id if chosen else (eligible[0].connector.id if eligible else None),
        job_name=(chosen.job_name if chosen else (job_name or (eligible[0].job_name if eligible else ""))),
        status=status,
        queue_url=queue_url,
        attempts_json=attempts,
        error_sanitized=attempts[-1]["error"] if attempts and status != "queued" else None,
        actor_id=actor_id,
        actor_email=actor_email,
    )
    db.add(trigger)
    await db.flush()

    build_id: str | None = None
    if status == "queued" and chosen is not None:
        branch_hint = (parameters or {}).get("BRANCH") if isinstance(parameters, dict) else None
        build = CIBuild(
            workspace_id=workspace_id,
            service_id=service_id,
            connector_id=chosen.connector.id,
            trigger_id=trigger.id,
            job_name=chosen.job_name,
            branch=(branch_hint.strip() if isinstance(branch_hint, str) and branch_hint.strip() else None),
            queue_id=parse_queue_id(queue_url),
            queue_url=queue_url,
            queue_reason="Queued on Jenkins controller",
            status="queued",
            created_by=actor_id,
            triggered_by_email=actor_email,
        )
        db.add(build)
        await db.flush()
        build_id = build.id
        await emit_realtime_event(
            db,
            workspace_id=workspace_id,
            event_type="build.queued",
            resource_type="ci_build",
            resource_id=build.id,
            payload={
                "id": build.id,
                "service_id": service_id,
                "job_name": build.job_name,
                "queue_id": build.queue_id,
                "status": "queued",
            },
        )

    append_audit_log(
        db,
        workspace_id=workspace_id,
        action="ci.build_triggered",
        resource_type="ci_build_trigger",
        resource_id=trigger.id,
        actor_id=actor_id,
        actor_email=actor_email,
        metadata={
            "service_id": service_id,
            "connector_id": trigger.connector_id,
            "build_id": build_id,
            "job_name": trigger.job_name,
            "status": status,
            "attempt_count": len(attempts),
        },
    )
    await db.commit()

    return {
        "status": status,
        "trigger_id": trigger.id,
        "build_id": build_id,
        "connector_id": chosen.connector.id if chosen else None,
        "connector_name": chosen.connector.display_name if chosen else None,
        "environment": chosen.connector.environment if chosen else None,
        "job_name": trigger.job_name,
        "queue_url": queue_url,
        "attempts": attempts,
        "error": trigger.error_sanitized,
    }
