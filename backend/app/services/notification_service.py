from datetime import datetime, timedelta, timezone
import json
from typing import Any
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crypto import mask_secret
from app.core.ssrf import ResolverFn, SSRFBlockedError, _default_resolver, validate_connector_url
from app.models.domain import NotificationChannel, Workspace
from app.notifiers.providers import AlertEvent, DiscordNotifier, SlackNotifier, WhatsAppNotifier
from app.services.audit_service import append_audit_log
from app.services.settings_service import get_credential_cipher, sanitize_connector_error

_SEVERITY_RANK = {"low": 1, "medium": 2, "high": 3, "critical": 4}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _encrypt_config(workspace_id: str, channel_id: str, cfg: dict[str, Any]) -> str:
    return get_credential_cipher().encrypt(
        json.dumps(cfg, separators=(",", ":")),
        workspace_id=workspace_id,
        connector_id=f"notifier:{channel_id}",
    )


def _decrypt_config(channel: NotificationChannel) -> dict[str, Any]:
    raw = get_credential_cipher().decrypt(
        channel.encrypted_config,
        workspace_id=channel.workspace_id,
        connector_id=f"notifier:{channel.id}",
    )
    return json.loads(raw)


def _mask_config(channel: NotificationChannel) -> dict[str, Any]:
    try:
        cfg = _decrypt_config(channel)
    except Exception:
        return {"webhook_url_masked": "****"}
    out: dict[str, Any] = {}
    if cfg.get("webhook_url"):
        out["webhook_url_masked"] = mask_secret(str(cfg["webhook_url"]))
    if cfg.get("access_token"):
        out["access_token_masked"] = mask_secret(str(cfg["access_token"]))
    if cfg.get("mode"):
        out["mode"] = cfg["mode"]
    if cfg.get("target_phone"):
        out["target_phone_masked"] = mask_secret(str(cfg["target_phone"]))
    if cfg.get("phone_number_id"):
        out["phone_number_id"] = cfg["phone_number_id"]
    return out


def serialize_channel(channel: NotificationChannel) -> dict[str, Any]:
    return {
        "id": channel.id,
        "workspace_id": channel.workspace_id,
        "provider": channel.provider,
        "name": channel.name,
        "is_enabled": channel.is_enabled,
        "config_masked": _mask_config(channel),
        "routing_rules": dict(channel.routing_rules or {}),
        "last_sent_at": channel.last_sent_at.isoformat() if channel.last_sent_at else None,
        "last_error_sanitized": channel.last_error_sanitized,
        "created_at": channel.created_at.isoformat() if channel.created_at else None,
        "updated_at": channel.updated_at.isoformat() if channel.updated_at else None,
    }


def _validate_channel_urls(provider: str, cfg: dict[str, Any], *, resolver: ResolverFn = _default_resolver) -> None:
    url = str(cfg.get("webhook_url", "")).strip()
    if provider in {"slack", "discord"}:
        if not url:
            raise HTTPException(status_code=422, detail=f"{provider} channel requires webhook_url")
        validate_connector_url(url, resolver=resolver)
    elif provider == "whatsapp":
        if url:
            validate_connector_url(url, resolver=resolver)


def build_notifier(channel: NotificationChannel, *, resolver: ResolverFn = _default_resolver) -> SlackNotifier | DiscordNotifier | WhatsAppNotifier:
    cfg = _decrypt_config(channel)
    if channel.provider == "slack":
        return SlackNotifier(str(cfg.get("webhook_url", "")), resolver=resolver)
    if channel.provider == "discord":
        return DiscordNotifier(str(cfg.get("webhook_url", "")), resolver=resolver)
    return WhatsAppNotifier(
        mode=str(cfg.get("mode", "fonnte")),
        webhook_url=str(cfg.get("webhook_url", "")),
        access_token=str(cfg.get("access_token", "")),
        phone_number_id=str(cfg.get("phone_number_id", "")),
        target_phone=str(cfg.get("target_phone", "")),
        resolver=resolver,
    )


def should_dispatch_to_channel(channel: NotificationChannel, event: AlertEvent, *, now: datetime | None = None) -> bool:
    if not channel.is_enabled:
        return False
    if event.event_type == "test_alert":
        return True
    rules = channel.routing_rules or {}
    if event.event_type == "policy_gate_failed" and not rules.get("on_policy_fail", True):
        return False
    if event.event_type == "kev_detected" and not rules.get("on_kev_detected", True):
        return False
    if event.event_type == "sla_breach" and not rules.get("on_sla_breach", False):
        return False

    min_sev = str(rules.get("min_severity", "high")).lower()
    if _SEVERITY_RANK.get(event.severity.lower(), 3) < _SEVERITY_RANK.get(min_sev, 3):
        return False

    cooldown_mins = int(rules.get("cooldown_minutes", 15) or 0)
    if cooldown_mins > 0 and channel.last_sent_at is not None:
        current = _utcnow() if now is None else now
        last = channel.last_sent_at if channel.last_sent_at.tzinfo else channel.last_sent_at.replace(tzinfo=timezone.utc)
        if current - last < timedelta(minutes=cooldown_mins):
            return False
    return True


async def list_channels_db(db: AsyncSession, workspace_id: str) -> list[dict[str, Any]]:
    rows = (
        await db.execute(
            select(NotificationChannel)
            .where(
                NotificationChannel.workspace_id == workspace_id,
                NotificationChannel.deleted_at.is_(None),
            )
            .order_by(desc(NotificationChannel.created_at))
        )
    ).scalars().all()
    return [serialize_channel(c) for c in rows]


async def create_channel_db(
    db: AsyncSession,
    *,
    workspace_id: str,
    provider: str,
    name: str,
    is_enabled: bool,
    config: dict[str, Any],
    routing_rules: dict[str, Any],
    actor_id: str | None,
    actor_email: str | None,
    resolver: ResolverFn = _default_resolver,
) -> dict[str, Any]:
    try:
        _validate_channel_urls(provider, config, resolver=resolver)
    except SSRFBlockedError as exc:
        raise HTTPException(status_code=422, detail=f"Webhook URL blocked by SSRF policy: {exc}") from exc

    cid = str(uuid4())
    now = _utcnow()
    channel = NotificationChannel(
        id=cid,
        workspace_id=workspace_id,
        provider=provider,
        name=name.strip(),
        is_enabled=is_enabled,
        encrypted_config=_encrypt_config(workspace_id, cid, config),
        routing_rules=routing_rules,
        created_at=now,
        updated_at=now,
    )
    db.add(channel)
    append_audit_log(
        db,
        workspace_id=workspace_id,
        action="notifier.created",
        resource_type="notification_channel",
        resource_id=cid,
        actor_id=actor_id,
        actor_email=actor_email,
        metadata={"provider": provider, "name": channel.name},
    )
    await db.commit()
    await db.refresh(channel)
    return serialize_channel(channel)


async def update_channel_db(
    db: AsyncSession,
    *,
    workspace_id: str,
    channel_id: str,
    updates: dict[str, Any],
    actor_id: str | None,
    actor_email: str | None,
    resolver: ResolverFn = _default_resolver,
) -> dict[str, Any]:
    channel = (
        await db.execute(
            select(NotificationChannel).where(
                NotificationChannel.id == channel_id,
                NotificationChannel.workspace_id == workspace_id,
                NotificationChannel.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if channel is None:
        raise HTTPException(status_code=404, detail="Notification channel not found")

    if "config" in updates and updates["config"] is not None:
        merged_cfg = {**_decrypt_config(channel), **updates.pop("config")}
        try:
            _validate_channel_urls(channel.provider, merged_cfg, resolver=resolver)
        except SSRFBlockedError as exc:
            raise HTTPException(status_code=422, detail=f"Webhook URL blocked by SSRF policy: {exc}") from exc
        channel.encrypted_config = _encrypt_config(workspace_id, channel.id, merged_cfg)

    for key in ("name", "is_enabled", "routing_rules"):
        if key in updates and updates[key] is not None:
            setattr(channel, key, updates[key])
    channel.updated_at = _utcnow()

    append_audit_log(
        db,
        workspace_id=workspace_id,
        action="notifier.updated",
        resource_type="notification_channel",
        resource_id=channel.id,
        actor_id=actor_id,
        actor_email=actor_email,
        metadata={"provider": channel.provider, "fields": sorted(updates.keys())},
    )
    await db.commit()
    await db.refresh(channel)
    return serialize_channel(channel)


async def delete_channel_db(
    db: AsyncSession,
    *,
    workspace_id: str,
    channel_id: str,
    actor_id: str | None,
    actor_email: str | None,
) -> dict[str, str]:
    channel = (
        await db.execute(
            select(NotificationChannel).where(
                NotificationChannel.id == channel_id,
                NotificationChannel.workspace_id == workspace_id,
                NotificationChannel.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if channel is None:
        raise HTTPException(status_code=404, detail="Notification channel not found")
    channel.deleted_at = _utcnow()
    channel.deleted_by = actor_id
    channel.delete_reason = "archived from notifiers panel"
    channel.is_enabled = False
    append_audit_log(
        db,
        workspace_id=workspace_id,
        action="notifier.archived",
        resource_type="notification_channel",
        resource_id=channel_id,
        actor_id=actor_id,
        actor_email=actor_email,
        metadata={"provider": channel.provider, "name": channel.name},
    )
    await db.commit()
    return {"status": "archived", "channel_id": channel_id}


async def dispatch_security_event(
    db: AsyncSession,
    *,
    workspace_id: str,
    event: AlertEvent,
    resolver: ResolverFn = _default_resolver,
) -> dict[str, int]:
    """Best-effort, non-blocking dispatcher. Never raises on outbound delivery failure."""
    sent = skipped = failed = 0
    channels = (
        await db.execute(
            select(NotificationChannel).where(
                NotificationChannel.workspace_id == workspace_id,
                NotificationChannel.is_enabled.is_(True),
                NotificationChannel.deleted_at.is_(None),
            )
        )
    ).scalars().all()

    now = _utcnow()
    for channel in channels:
        if not should_dispatch_to_channel(channel, event, now=now):
            skipped += 1
            continue
        try:
            notifier = build_notifier(channel, resolver=resolver)
            await notifier.send(event, timeout=5.0)
            channel.last_sent_at = now
            channel.last_error_sanitized = None
            sent += 1
        except Exception as exc:
            _status, sanitized = sanitize_connector_error(exc)
            channel.last_error_sanitized = sanitized
            failed += 1
    if channels:
        await db.commit()
    return {"sent": sent, "skipped": skipped, "failed": failed}


async def send_test_alert_db(
    db: AsyncSession,
    *,
    workspace_id: str,
    channel_id: str,
    actor_id: str | None,
    actor_email: str | None,
    resolver: ResolverFn = _default_resolver,
) -> dict[str, Any]:
    channel = (
        await db.execute(
            select(NotificationChannel).where(
                NotificationChannel.id == channel_id,
                NotificationChannel.workspace_id == workspace_id,
                NotificationChannel.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if channel is None:
        raise HTTPException(status_code=404, detail="Notification channel not found")

    ws = await db.get(Workspace, workspace_id)
    event = AlertEvent(
        event_type="test_alert",
        workspace_name=ws.name if ws else "DevSecOps Hub",
        service_name="control-plane",
        title="Test Security Alert",
        summary="Connectivity verified from DevSecOps Hub outbound notifier.",
        severity="high",
        verdict="TEST",
    )
    ok = True
    err_msg: str | None = None
    now = _utcnow()
    try:
        notifier = build_notifier(channel, resolver=resolver)
        await notifier.send(event, timeout=5.0)
        channel.last_sent_at = now
        channel.last_error_sanitized = None
    except Exception as exc:
        ok = False
        _st, err_msg = sanitize_connector_error(exc)
        channel.last_error_sanitized = err_msg

    append_audit_log(
        db,
        workspace_id=workspace_id,
        action="notifier.test_alert",
        resource_type="notification_channel",
        resource_id=channel.id,
        actor_id=actor_id,
        actor_email=actor_email,
        metadata={"provider": channel.provider, "ok": ok, "error": err_msg},
    )
    await db.commit()
    await db.refresh(channel)
    return {"ok": ok, "error": err_msg, "channel": serialize_channel(channel)}
