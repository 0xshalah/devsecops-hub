import asyncio
from datetime import datetime, timezone
import ipaddress
from typing import Any
from uuid import UUID

import httpx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.crypto import CredentialCipher, decode_key, generate_key, mask_secret
from app.core.ssrf import PERMANENTLY_BLOCKED_NETWORKS, SSRFBlockedError
from app.models.domain import ThreatIntelCache, WorkspaceSettings
from app.services.audit_service import append_audit_log

SYNC_COOLDOWN_SECONDS = 60
HEALTH_TIMEOUT_SECONDS = 5.0

_ephemeral_fallback_key: bytes | None = None


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def get_credential_cipher() -> CredentialCipher:
    global _ephemeral_fallback_key
    raw_b64 = settings.credentials_encryption_key.strip()
    if raw_b64:
        key_bytes = decode_key(raw_b64)
    else:
        if _ephemeral_fallback_key is None:
            _ephemeral_fallback_key = decode_key(generate_key())
        key_bytes = _ephemeral_fallback_key
    return CredentialCipher({"v1": key_bytes}, active_version="v1")


def validate_ssrf_allowlist(entries: list[str]) -> list[str]:
    cleaned: list[str] = []
    for raw in entries:
        item = raw.strip().lower()
        if not item:
            continue
        try:
            net = ipaddress.ip_network(item, strict=False)
        except ValueError:
            # Not a CIDR: allow as a hostname, but never cloud metadata names.
            if item in {"metadata.google.internal", "instance-data"}:
                raise SSRFBlockedError(f"Cloud metadata hostname cannot be allowlisted: {item}")
            cleaned.append(item)
            continue
        # NOTE: SSRFBlockedError subclasses ValueError, so keep this check out of the
        # try/except above or the guard silently accepts metadata/link-local CIDRs.
        if any(net.overlaps(blocked) for blocked in PERMANENTLY_BLOCKED_NETWORKS):
            raise SSRFBlockedError(f"Link-local/metadata network cannot be allowlisted: {item}")
        cleaned.append(item)
    return cleaned


def sanitize_connector_error(exc: Exception) -> tuple[str, str]:
    if isinstance(exc, asyncio.TimeoutError | httpx.TimeoutException):
        return "unreachable", "Connection timed out after 5 seconds"
    if isinstance(exc, SSRFBlockedError):
        return "unreachable", "Target URL blocked by SSRF policy"
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        if code in {401, 403}:
            return "auth_error", f"Authentication failed (HTTP {code})"
        return "degraded", f"Upstream returned HTTP {code}"
    if isinstance(exc, httpx.ConnectError | OSError):
        return "unreachable", "Unable to reach connector endpoint"
    return "degraded", "Connector check failed"


async def run_connector_health_check(
    connector: Any, *, timeout_seconds: float = HEALTH_TIMEOUT_SECONDS
) -> tuple[str, str | None]:
    try:
        ok = await asyncio.wait_for(connector.test_connection(), timeout=timeout_seconds)
        return ("healthy", None) if ok else ("auth_error", "Connector rejected credentials")
    except Exception as exc:
        return sanitize_connector_error(exc)


def remaining_sync_cooldown(
    last_requested_at: datetime | None,
    *,
    cooldown_seconds: int = SYNC_COOLDOWN_SECONDS,
    now: datetime | None = None,
) -> int:
    if last_requested_at is None:
        return 0
    current = utcnow() if now is None else now
    ref = last_requested_at if last_requested_at.tzinfo else last_requested_at.replace(tzinfo=timezone.utc)
    elapsed = (current - ref).total_seconds()
    if elapsed >= cooldown_seconds:
        return 0
    return max(1, int(cooldown_seconds - elapsed + 0.999))


async def get_or_create_workspace_settings(
    db: AsyncSession, workspace_id: str, *, commit: bool = True
) -> WorkspaceSettings:
    row = await db.get(WorkspaceSettings, workspace_id)
    if row is not None:
        return row
    row = WorkspaceSettings(workspace_id=workspace_id)
    db.add(row)
    if commit:
        await db.commit()
        await db.refresh(row)
    else:
        await db.flush()
    return row


def _safe_decrypt_masked(row: WorkspaceSettings) -> str:
    ct = row.webhook_signing_secret_encrypted
    if not ct:
        return ""
    try:
        plain = get_credential_cipher().decrypt(
            ct, workspace_id=row.workspace_id, connector_id="workspace_settings"
        )
        return mask_secret(plain)
    except Exception:
        return "****"


async def serialize_workspace_settings(db: AsyncSession, row: WorkspaceSettings) -> dict[str, Any]:
    ti_stmt = select(
        func.count(ThreatIntelCache.cve_id),
        func.max(ThreatIntelCache.updated_at),
    )
    cve_count, last_synced = (await db.execute(ti_stmt)).one()
    return {
        "workspace_id": row.workspace_id,
        "mode": row.mode,
        "timezone": row.timezone,
        "raw_sarif_retention_days": row.raw_sarif_retention_days,
        "block_on_kev": row.block_on_kev,
        "block_on_critical_count": row.block_on_critical_count,
        "kev_sla_override_days": row.kev_sla_override_days,
        "default_sla_days": {
            "P0_CRITICAL": row.default_sla_critical_days,
            "P1_HIGH": row.default_sla_high_days,
            "P2_MEDIUM": row.default_sla_medium_days,
            "P3_LOW": row.default_sla_low_days,
        },
        "composite_risk_weights": dict(row.composite_risk_weights or {}),
        "sla_targets_days": dict(row.sla_targets_days or {}),
        "max_risk_acceptance_days": row.max_risk_acceptance_days,
        "allow_private_connector_hosts": list(row.allow_private_connector_hosts or []),
        "notification_routing": dict(row.notification_routing or {}),
        "webhook_signing_secret_masked": _safe_decrypt_masked(row),
        "encryption_key_version": row.active_key_version,
        "sso_enforced": bool(row.sso_enforced),
        "sso_provider": row.sso_provider,
        "threat_intel_cache": {
            "cve_count": int(cve_count or 0),
            "last_synced_at": last_synced.isoformat() if last_synced else None,
        },
    }


async def patch_workspace_settings(
    db: AsyncSession,
    *,
    workspace_id: str,
    updates: dict[str, Any],
    changed_fields: set[str],
    actor_id: str | None,
    actor_email: str | None,
) -> dict[str, Any]:
    row = await get_or_create_workspace_settings(db, workspace_id, commit=False)

    if "allow_private_connector_hosts" in updates:
        updates["allow_private_connector_hosts"] = validate_ssrf_allowlist(
            updates["allow_private_connector_hosts"]
        )

    if "webhook_signing_secret" in updates:
        raw_secret = str(updates.pop("webhook_signing_secret"))
        row.webhook_signing_secret_encrypted = get_credential_cipher().encrypt(
            raw_secret,
            workspace_id=workspace_id,
            connector_id="workspace_settings",
        )

    for key, value in updates.items():
        setattr(row, key, value)

    if "sla_targets_days" in updates and isinstance(updates["sla_targets_days"], dict):
        sla = updates["sla_targets_days"]
        row.kev_sla_override_days = int(sla.get("kev", row.kev_sla_override_days))
        row.default_sla_critical_days = int(sla.get("P0_CRITICAL", row.default_sla_critical_days))
        row.default_sla_high_days = int(sla.get("P1_HIGH", row.default_sla_high_days))
        row.default_sla_medium_days = int(sla.get("P2_MEDIUM", row.default_sla_medium_days))
        row.default_sla_low_days = int(sla.get("P3_LOW", row.default_sla_low_days))

    try:
        row.updated_by = str(UUID(actor_id)) if actor_id else None
    except ValueError:
        row.updated_by = None
    row.updated_at = utcnow()

    append_audit_log(
        db,
        workspace_id=workspace_id,
        action="settings.updated",
        resource_type="workspace_settings",
        resource_id=workspace_id,
        actor_id=actor_id,
        actor_email=actor_email,
        metadata={"changed_fields": sorted(changed_fields)},
    )
    await db.commit()
    await db.refresh(row)
    return await serialize_workspace_settings(db, row)


DEFAULT_SLA_TARGETS_DAYS: dict[str, int] = {
    "kev": 7,
    "P0_CRITICAL": 7,
    "P1_HIGH": 14,
    "P2_MEDIUM": 30,
    "P3_LOW": 90,
}
DEFAULT_COMPOSITE_RISK_WEIGHTS: dict[str, float] = {
    "cvss": 0.35,
    "epss": 0.30,
    "kev": 0.25,
    "exposure": 0.15,
}
DEFAULT_RAW_SARIF_RETENTION_DAYS = 90
RESETTABLE_SECTIONS = frozenset({"sla", "risk_weights", "retention"})


async def reset_workspace_settings_defaults(
    db: AsyncSession,
    *,
    workspace_id: str,
    sections: set[str],
    actor_id: str | None,
    actor_email: str | None,
) -> dict[str, Any]:
    """Put the chosen policy sections back to their factory defaults and record it in the audit trail."""
    unknown = sections - RESETTABLE_SECTIONS
    if unknown or not sections:
        raise ValueError(f"Unknown settings section: {', '.join(sorted(unknown)) or 'none'}")
    row = await get_or_create_workspace_settings(db, workspace_id, commit=False)
    if "sla" in sections:
        row.default_sla_critical_days = 7
        row.default_sla_high_days = 30
        row.default_sla_medium_days = 90
        row.default_sla_low_days = 180
        row.kev_sla_override_days = 3
        row.sla_targets_days = dict(DEFAULT_SLA_TARGETS_DAYS)
    if "risk_weights" in sections:
        row.composite_risk_weights = dict(DEFAULT_COMPOSITE_RISK_WEIGHTS)
    if "retention" in sections:
        row.raw_sarif_retention_days = DEFAULT_RAW_SARIF_RETENTION_DAYS

    try:
        row.updated_by = str(UUID(actor_id)) if actor_id else None
    except ValueError:
        row.updated_by = None
    row.updated_at = utcnow()
    append_audit_log(
        db,
        workspace_id=workspace_id,
        action="settings.defaults_restored",
        resource_type="workspace_settings",
        resource_id=workspace_id,
        actor_id=actor_id,
        actor_email=actor_email,
        metadata={"sections": sorted(sections)},
    )
    await db.commit()
    await db.refresh(row)
    return await serialize_workspace_settings(db, row)
