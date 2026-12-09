"""Background health probes for Jenkins controllers.

The probe is deliberately separate from the manual `Test` action: it writes no audit row per cycle,
uses a short timeout, and never touches credentials in logs. A stale bad status is ignored by the
resolver, so a single transient probe failure cannot strand all triggers.
"""

import asyncio
import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.metrics import inc_counter
from app.core.ssrf import safe_request
from app.models.domain import CIConnection
from app.services.connectors_service import (
    _private_http_allowed,
    build_jenkins_auth_headers,
    resolve_effective_allowlist,
)
from app.services.settings_service import get_or_create_workspace_settings, sanitize_connector_error, utcnow

logger = logging.getLogger(__name__)

PROBE_TIMEOUT_SECONDS = 3.0


async def probe_jenkins_connector(
    db: AsyncSession,
    row: CIConnection,
    *,
    timeout_seconds: float = PROBE_TIMEOUT_SECONDS,
) -> str:
    ws_settings = await get_or_create_workspace_settings(db, row.workspace_id, commit=False)
    allowlist = resolve_effective_allowlist(ws_settings.allow_private_connector_hosts)
    probe_url = f"{row.base_url.rstrip('/')}/api/json?tree=mode"
    allow_http = _private_http_allowed(probe_url, allowlist)
    headers = build_jenkins_auth_headers(row)
    try:
        resp = await safe_request(
            "GET",
            probe_url,
            allow_private_hosts=allowlist,
            allow_http=allow_http,
            headers=headers or None,
            timeout=timeout_seconds,
        )
        if resp.status_code in {401, 403}:
            status, error = "auth_error", f"Authentication failed (HTTP {resp.status_code})"
        elif 200 <= resp.status_code < 400:
            status, error = "healthy", None
        else:
            status, error = "degraded", f"Upstream returned HTTP {resp.status_code}"
    except Exception as exc:  # noqa: BLE001 - sanitized below
        status, error = sanitize_connector_error(exc)

    row.last_health_status = status
    row.last_health_checked_at = utcnow()
    row.last_error_sanitized = error
    row.updated_at = utcnow()
    inc_counter("connector_probe_total", status=status, provider="jenkins")
    return status


async def probe_workspace_jenkins(
    db: AsyncSession,
    workspace_id: str,
    *,
    timeout_seconds: float = PROBE_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    rows = list(
        (
            await db.execute(
                select(CIConnection).where(
                    CIConnection.workspace_id == workspace_id,
                    CIConnection.provider == "jenkins",
                    CIConnection.is_active.is_(True),
                    CIConnection.deleted_at.is_(None),
                )
            )
        )
        .scalars()
        .all()
    )
    results: dict[str, str] = {}
    for row in rows:
        results[row.id] = await probe_jenkins_connector(db, row, timeout_seconds=timeout_seconds)
    await db.commit()
    return {"workspace_id": workspace_id, "probed": len(rows), "statuses": results}


async def jenkins_health_loop(interval_seconds: int) -> None:
    """Probe every workspace with an active Jenkins connector, forever."""
    from app.core.database import get_session_factory

    interval = max(30, interval_seconds)
    while True:
        try:
            factory = get_session_factory()
            async with factory() as session:
                workspace_ids = list(
                    (
                        await session.execute(
                            select(CIConnection.workspace_id)
                            .where(
                                CIConnection.provider == "jenkins",
                                CIConnection.is_active.is_(True),
                            )
                            .distinct()
                        )
                    ).scalars().all()
                )
            for workspace_id in workspace_ids:
                async with factory() as session:
                    try:
                        await probe_workspace_jenkins(session, workspace_id)
                    except Exception as exc:  # noqa: BLE001 - one workspace must not stop the loop
                        await session.rollback()
                        logger.warning(
                            "Jenkins health probe failed for %s: %s",
                            workspace_id,
                            type(exc).__name__,
                        )
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - keep the loop alive
            logger.warning("Jenkins health probe cycle failed: %s", type(exc).__name__)
        await asyncio.sleep(interval)


def probe_interval() -> int:
    return max(0, int(settings.jenkins_health_probe_seconds or 0))
