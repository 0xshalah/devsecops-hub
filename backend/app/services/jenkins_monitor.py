"""Server-side JenkinsBuildMonitor (DB-leased poller) and in-process SSE BuildEventBus."""

import asyncio
from collections import defaultdict
from datetime import datetime, timedelta, timezone
import logging
import os
from typing import Any
from uuid import uuid4

from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.domain import CIBuild, CIBuildArtifact, CIBuildLogChunk, CIConnection
from app.services.connectors_service import _decrypt_connector_secret, resolve_effective_allowlist
from app.services.jenkins_builds import (
    fetch_build,
    fetch_console,
    fetch_stages,
    redact_console_text,
    resolve_queue_item,
)
from app.services.realtime_service import emit_many
from app.services.settings_service import get_or_create_workspace_settings, sanitize_connector_error

logger = logging.getLogger(__name__)

TERMINAL_BUILD_STATUSES = frozenset({"success", "failure", "aborted", "unstable", "unknown"})
ACTIVE_BUILD_STATUSES = ("queued", "running")
TRUNCATION_MARKER = "\n[... console log truncated at maximum build log limit ...]\n"
_MAX_QUEUE_MISSING_POLLS = 4
_MAX_BUILD_ERRORS_BEFORE_UNKNOWN = 12


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


class BuildEventBus:
    """In-process pub/sub bus for SSE build streams with per-workspace concurrency limits."""

    def __init__(self) -> None:
        self._subscribers: dict[str, set[asyncio.Queue[dict[str, Any]]]] = defaultdict(set)
        self._workspace_counts: dict[str, int] = defaultdict(int)

    def can_subscribe(self, workspace_id: str) -> bool:
        limit = max(1, int(settings.ci_build_max_sse_per_workspace or 20))
        return self._workspace_counts[workspace_id] < limit

    def subscribe(self, workspace_id: str, build_id: str) -> asyncio.Queue[dict[str, Any]]:
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=128)
        self._subscribers[build_id].add(q)
        self._workspace_counts[workspace_id] += 1
        return q

    def unsubscribe(self, workspace_id: str, build_id: str, q: asyncio.Queue[dict[str, Any]]) -> None:
        subs = self._subscribers.get(build_id)
        if subs and q in subs:
            subs.discard(q)
            if not subs:
                self._subscribers.pop(build_id, None)
        if self._workspace_counts.get(workspace_id, 0) > 0:
            self._workspace_counts[workspace_id] -= 1

    def publish(self, build_id: str, event_type: str, data: dict[str, Any], event_id: str | None = None) -> None:
        subs = self._subscribers.get(build_id)
        if not subs:
            return
        msg = {"event": event_type, "data": data, "id": event_id}
        for q in list(subs):
            try:
                q.put_nowait(msg)
            except asyncio.QueueFull:
                try:
                    q.get_nowait()
                    q.put_nowait(msg)
                except asyncio.QueueEmpty:
                    pass


build_event_bus = BuildEventBus()


def serialize_build(row: CIBuild) -> dict[str, Any]:
    """Public build representation. NEVER exposes build_url, queue_url, or credentials."""
    return {
        "id": row.id,
        "workspace_id": row.workspace_id,
        "service_id": row.service_id,
        "connector_id": row.connector_id,
        "trigger_id": row.trigger_id,
        "job_name": row.job_name,
        "branch": row.branch,
        "commit_sha": row.commit_sha,
        "queue_id": row.queue_id,
        "queue_reason": row.queue_reason,
        "build_number": row.build_number,
        "status": row.status,
        "result": row.result,
        "duration_ms": row.duration_ms,
        "estimated_duration_ms": row.estimated_duration_ms,
        "queue_duration_ms": row.queue_duration_ms,
        "started_at": row.started_at.isoformat() if row.started_at else None,
        "completed_at": row.completed_at.isoformat() if row.completed_at else None,
        "stages": list(row.stage_json or []),
        "stage_updated_at": row.stage_updated_at.isoformat() if row.stage_updated_at else None,
        "wfapi_available": row.wfapi_available,
        "log_bytes": int(row.log_bytes or 0),
        "log_truncated": bool(row.log_truncated),
        "last_polled_at": row.last_polled_at.isoformat() if row.last_polled_at else None,
        "last_error_sanitized": row.last_error_sanitized,
        "triggered_by_email": row.triggered_by_email,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def serialize_artifact(row: CIBuildArtifact) -> dict[str, Any]:
    return {
        "id": row.id,
        "build_id": row.build_id,
        "file_name": row.file_name,
        "relative_path": row.relative_path,
        "size_bytes": row.size_bytes,
        "content_type": row.content_type,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


async def claim_build_lease(
    db: AsyncSession,
    build_id: str,
    worker_id: str,
    lease_seconds: int = 12,
) -> bool:
    """Atomically claim a short polling lease so multiple backend workers never double-poll."""
    now = _utcnow()
    until = now + timedelta(seconds=lease_seconds)
    stmt = (
        update(CIBuild)
        .where(
            CIBuild.id == build_id,
            CIBuild.status.in_(ACTIVE_BUILD_STATUSES),
            or_(
                CIBuild.lease_until.is_(None),
                CIBuild.lease_until < now,
                CIBuild.lease_owner == worker_id,
            ),
        )
        .values(lease_owner=worker_id, lease_until=until)
    )
    res = await db.execute(stmt)
    await db.commit()
    return (res.rowcount or 0) > 0


async def _append_console_chunk(
    db: AsyncSession,
    build: CIBuild,
    raw_text: str,
    next_offset: int,
    extra_secrets: list[str],
) -> dict[str, Any] | None:
    if not raw_text:
        return None
    start_offset = int(build.log_bytes or 0)
    if next_offset <= start_offset:
        return None

    max_bytes = max(1024, int(settings.ci_build_max_log_bytes or (2 * 1024 * 1024)))
    if build.log_truncated:
        return None

    redacted = redact_console_text(raw_text, extra_secrets=extra_secrets)
    encoded = redacted.encode("utf-8")
    truncated_now = False
    if start_offset + len(encoded) > max_bytes:
        allowed = max(0, max_bytes - start_offset)
        redacted = encoded[:allowed].decode("utf-8", errors="ignore") + TRUNCATION_MARKER
        truncated_now = True

    existing_same = (
        await db.execute(
            select(CIBuildLogChunk.id).where(
                CIBuildLogChunk.build_id == build.id,
                CIBuildLogChunk.start_offset == start_offset,
            )
        )
    ).first()
    if existing_same is not None:
        return None

    max_seq = (
        await db.execute(
            select(func.coalesce(func.max(CIBuildLogChunk.seq), 0)).where(
                CIBuildLogChunk.build_id == build.id
            )
        )
    ).scalar_one()
    next_seq = int(max_seq) + 1
    chunk = CIBuildLogChunk(
        id=str(uuid4()),
        workspace_id=build.workspace_id,
        build_id=build.id,
        seq=next_seq,
        start_offset=start_offset,
        content=redacted,
        created_at=_utcnow(),
    )
    db.add(chunk)
    build.log_bytes = max_bytes if truncated_now else next_offset
    if truncated_now:
        build.log_truncated = True
    return {"seq": next_seq, "start": start_offset, "text": redacted, "next_start": int(build.log_bytes)}


async def _sync_artifacts(
    db: AsyncSession, build: CIBuild, artifacts: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    if not artifacts:
        return []
    existing_rows = list(
        (
            await db.execute(
                select(CIBuildArtifact).where(CIBuildArtifact.build_id == build.id)
            )
        )
        .scalars()
        .all()
    )
    by_path = {row.relative_path: row for row in existing_rows}
    changed = False
    for item in artifacts:
        rel = item["relative_path"]
        if rel not in by_path:
            row = CIBuildArtifact(
                id=str(uuid4()),
                workspace_id=build.workspace_id,
                build_id=build.id,
                file_name=item["file_name"],
                relative_path=rel,
                size_bytes=item.get("size_bytes"),
                content_type=item.get("content_type"),
                created_at=_utcnow(),
            )
            db.add(row)
            by_path[rel] = row
            changed = True
    if changed:
        await db.flush()
        return [serialize_artifact(r) for r in by_path.values()]
    return []


def _extract_connector_secrets(connector: CIConnection) -> list[str]:
    secrets_list: list[str] = []
    if connector.credentials_ciphertext:
        try:
            plain = _decrypt_connector_secret(connector)
            secrets_list.append(plain)
            if ":" in plain:
                _, tok = plain.split(":", 1)
                secrets_list.append(tok)
        except Exception:  # noqa: BLE001 - best-effort redaction enrichment
            pass
    return secrets_list


async def _poll_queue_phase(
    build: CIBuild, connector: CIConnection, allowlist: list[str]
) -> bool:
    if not build.queue_url:
        build.status = "unknown"
        build.completed_at = _utcnow()
        build.last_error_sanitized = "Build queue metadata unavailable"
        return True
    q_info = await resolve_queue_item(connector, build.queue_url, allowlist=allowlist)
    state = q_info["state"]
    if state == "started":
        build.build_number = q_info["build_number"]
        build.build_url = q_info["build_url"]
        build.queue_duration_ms = q_info.get("queue_duration_ms")
        build.queue_reason = None
        build.status = "running"
        build.started_at = build.started_at or _utcnow()
        build.consecutive_errors = 0
        return True
    if state == "cancelled":
        build.status = "aborted"
        build.result = "aborted"
        build.queue_reason = q_info.get("reason")
        build.completed_at = _utcnow()
        return True
    if state == "missing":
        build.consecutive_errors += 1
        build.queue_reason = q_info.get("reason")
        if build.consecutive_errors >= _MAX_QUEUE_MISSING_POLLS:
            build.status = "unknown"
            build.completed_at = _utcnow()
            build.last_error_sanitized = "Build disappeared from Jenkins queue"
        return True
    build.queue_reason = q_info.get("reason")
    build.consecutive_errors = 0
    return False


async def _poll_running_phase(
    db: AsyncSession, build: CIBuild, connector: CIConnection, allowlist: list[str]
) -> dict[str, Any]:
    events: dict[str, Any] = {}
    info = await fetch_build(connector, build.build_url or "", allowlist=allowlist)
    if info.get("missing"):
        build.status = "unknown"
        build.completed_at = _utcnow()
        build.last_error_sanitized = "Build no longer exists on Jenkins controller"
        events["status_changed"] = True
        return events

    prev_status = build.status
    build.build_number = info.get("build_number") or build.build_number
    build.status = info["status"]
    build.result = info.get("result")
    build.duration_ms = info.get("duration_ms") or build.duration_ms
    build.estimated_duration_ms = info.get("estimated_duration_ms") or build.estimated_duration_ms
    build.started_at = info.get("started_at") or build.started_at or _utcnow()
    build.branch = info.get("branch") or build.branch
    build.commit_sha = info.get("commit_sha") or build.commit_sha
    build.consecutive_errors = 0
    build.last_error_sanitized = None
    if build.status in TERMINAL_BUILD_STATUSES:
        build.completed_at = build.completed_at or _utcnow()
    if build.status != prev_status or build.status in TERMINAL_BUILD_STATUSES:
        events["status_changed"] = True

    wf_ok, stages = await fetch_stages(connector, build.build_url or "", allowlist=allowlist)
    build.wfapi_available = wf_ok
    if wf_ok and stages != (build.stage_json or []):
        build.stage_json = stages
        build.stage_updated_at = _utcnow()
        events["stages"] = stages

    console = await fetch_console(
        connector, build.build_url or "", int(build.log_bytes or 0), allowlist=allowlist
    )
    chunk_evt = await _append_console_chunk(
        db, build, console.get("text") or "", int(console.get("next_offset") or 0), _extract_connector_secrets(connector)
    )
    if chunk_evt:
        events["log"] = chunk_evt

    synced_artifacts = await _sync_artifacts(db, build, info.get("artifacts") or [])
    if synced_artifacts:
        events["artifacts"] = synced_artifacts
    return events


async def poll_single_build(
    db: AsyncSession, build_id: str, *, worker_id: str | None = None
) -> bool:
    """Poll one active CIBuild under a DB lease and publish updates to BuildEventBus."""
    owner = worker_id or f"worker-{os.getpid()}-{uuid4().hex[:6]}"
    if not await claim_build_lease(db, build_id, owner):
        return False

    build = await db.get(CIBuild, build_id)
    if build is None or build.status in TERMINAL_BUILD_STATUSES:
        return False

    connector = await db.get(CIConnection, build.connector_id) if build.connector_id else None
    if connector is None:
        build.status = "unknown"
        build.completed_at = _utcnow()
        build.last_error_sanitized = "Jenkins connector no longer configured"
        await db.commit()
        build_event_bus.publish(build.id, "done", {"status": build.status, "result": build.result})
        return True

    ws_settings = await get_or_create_workspace_settings(db, build.workspace_id, commit=False)
    allowlist = resolve_effective_allowlist(ws_settings.allow_private_connector_hosts)
    now = _utcnow()
    build.last_polled_at = now
    was_queued = build.status == "queued" and not build.build_url
    events: dict[str, Any] = {}

    try:
        if was_queued:
            changed = await _poll_queue_phase(build, connector, allowlist)
            if changed:
                events["status_changed"] = True
        if build.build_url and build.status not in TERMINAL_BUILD_STATUSES:
            run_events = await _poll_running_phase(db, build, connector, allowlist)
            events.update(run_events)
    except Exception as exc:  # noqa: BLE001 - never crash monitor loop
        _, err_msg = sanitize_connector_error(exc)
        build.consecutive_errors = int(build.consecutive_errors or 0) + 1
        build.last_error_sanitized = err_msg or "Jenkins controller unreachable"
        if build.consecutive_errors >= _MAX_BUILD_ERRORS_BEFORE_UNKNOWN:
            build.status = "unknown"
            build.completed_at = _utcnow()
            events["status_changed"] = True

    build.updated_at = _utcnow()
    build.lease_until = None

    rt_outbox: list[dict[str, Any]] = []
    if was_queued and build.build_number is not None:
        rt_outbox.append(
            {
                "workspace_id": build.workspace_id,
                "event_type": "build.started",
                "resource_type": "ci_build",
                "resource_id": build.id,
                "payload": {
                    "id": build.id,
                    "service_id": build.service_id,
                    "job_name": build.job_name,
                    "build_number": build.build_number,
                    "status": build.status,
                    "branch": build.branch,
                    "commit_sha": build.commit_sha,
                },
            }
        )
    if events.get("stages"):
        rt_outbox.append(
            {
                "workspace_id": build.workspace_id,
                "event_type": "build.stage",
                "resource_type": "ci_build",
                "resource_id": build.id,
                "payload": {
                    "id": build.id,
                    "service_id": build.service_id,
                    "job_name": build.job_name,
                    "build_number": build.build_number,
                    "stage_count": len(events["stages"]),
                    "stages": [
                        {
                            "name": s.get("name"),
                            "status": s.get("status"),
                            "duration_ms": s.get("duration_ms"),
                        }
                        for s in events["stages"][:25]
                    ],
                },
            }
        )
    if events.get("artifacts"):
        rt_outbox.append(
            {
                "workspace_id": build.workspace_id,
                "event_type": "build.artifact",
                "resource_type": "ci_build",
                "resource_id": build.id,
                "payload": {
                    "id": build.id,
                    "service_id": build.service_id,
                    "job_name": build.job_name,
                    "build_number": build.build_number,
                    "artifact_count": len(events["artifacts"]),
                },
            }
        )
    if build.status in TERMINAL_BUILD_STATUSES:
        rt_outbox.append(
            {
                "workspace_id": build.workspace_id,
                "event_type": "build.completed",
                "resource_type": "ci_build",
                "resource_id": build.id,
                "payload": {
                    "id": build.id,
                    "service_id": build.service_id,
                    "job_name": build.job_name,
                    "build_number": build.build_number,
                    "status": build.status,
                    "result": build.result,
                    "duration_ms": build.duration_ms,
                },
            }
        )
    if rt_outbox:
        await emit_many(db, rt_outbox)
    await db.commit()

    serialized = serialize_build(build)
    if events.get("status_changed"):
        build_event_bus.publish(build.id, "status", serialized)
    if events.get("stages"):
        build_event_bus.publish(build.id, "stage", {"stages": events["stages"], "wfapi_available": build.wfapi_available})
    if events.get("log"):
        log_evt = events["log"]
        build_event_bus.publish(build.id, "log", log_evt, event_id=str(log_evt["seq"]))
    if events.get("artifacts"):
        build_event_bus.publish(build.id, "artifact", {"artifacts": events["artifacts"]})
    if build.status in TERMINAL_BUILD_STATUSES:
        build_event_bus.publish(build.id, "done", {"status": build.status, "result": build.result})
    return True


async def poll_active_builds_once(session_factory: Any, *, worker_id: str) -> int:
    """Scan active builds and poll each one respecting backoff."""
    now = _utcnow()
    async with session_factory() as db:
        rows = list(
            (
                await db.execute(
                    select(CIBuild).where(CIBuild.status.in_(ACTIVE_BUILD_STATUSES)).limit(50)
                )
            )
            .scalars()
            .all()
        )
    polled = 0
    for row in rows:
        backoff = min(15.0, float(settings.ci_build_poll_interval_seconds or 2.0) * (2 ** min(int(row.consecutive_errors or 0), 3)))
        last_p = _ensure_utc(row.last_polled_at)
        if last_p is not None and (now - last_p).total_seconds() < backoff:
            continue
        async with session_factory() as db:
            if await poll_single_build(db, row.id, worker_id=worker_id):
                polled += 1
    return polled


async def jenkins_build_monitor_loop() -> None:
    """Bounded async background task resuming and tracking all active Jenkins builds."""
    from app.core.database import get_session_factory

    worker_id = f"monitor-{os.getpid()}-{uuid4().hex[:6]}"
    base_interval = max(1.0, float(settings.ci_build_poll_interval_seconds or 2.0))
    while True:
        try:
            await poll_active_builds_once(get_session_factory(), worker_id=worker_id)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - keep monitor alive
            logger.warning("Jenkins build monitor cycle failed: %s", type(exc).__name__)
        await asyncio.sleep(base_interval)
