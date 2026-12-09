from dataclasses import dataclass, field
import re
from typing import Any

from app.core.config import settings
from app.core.pii_redaction import redact_pii
from app.core.ssrf import ResolverFn, _default_resolver, safe_request


def _default_findings_url() -> str:
    return f"{settings.app_base_url.rstrip('/')}/dashboard/findings"


@dataclass(frozen=True)
class AlertEvent:
    event_type: str  # policy_gate_failed | kev_detected | sla_breach | test_alert
    workspace_name: str
    service_name: str
    title: str
    summary: str
    severity: str = "high"
    verdict: str = "FAIL"
    kev_count: int = 0
    critical_count: int = 0
    findings_url: str = field(default_factory=_default_findings_url)


def _sanitize_msg(text: str, *, max_len: int = 400) -> str:
    cleaned = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]+", " ", (text or "")).strip()
    return redact_pii(cleaned)[:max_len]


class SlackNotifier:
    """Sends concise Slack Block Kit security alerts via Incoming Webhook."""

    provider = "slack"

    def __init__(self, webhook_url: str, *, resolver: ResolverFn = _default_resolver) -> None:
        self.webhook_url = webhook_url.strip()
        self._resolver = resolver

    def build_payload(self, event: AlertEvent) -> dict[str, Any]:
        header = _sanitize_msg(f"[{event.verdict}] {event.title}", max_len=140)
        body = _sanitize_msg(event.summary, max_len=500)
        return {
            "text": f"{header} â€” {event.service_name}",
            "blocks": [
                {"type": "header", "text": {"type": "plain_text", "text": header}},
                {
                    "type": "section",
                    "fields": [
                        {"type": "mrkdwn", "text": f"*Workspace:*\n{_sanitize_msg(event.workspace_name, max_len=80)}"},
                        {"type": "mrkdwn", "text": f"*Service:*\n{_sanitize_msg(event.service_name, max_len=80)}"},
                        {"type": "mrkdwn", "text": f"*Gate Verdict:*\n`{_sanitize_msg(event.verdict, max_len=24)}`"},
                        {"type": "mrkdwn", "text": f"*KEV / Critical:*\n{event.kev_count} KEV Â· {event.critical_count} Critical"},
                    ],
                },
                {"type": "section", "text": {"type": "mrkdwn", "text": body}},
                {
                    "type": "context",
                    "elements": [
                        {"type": "mrkdwn", "text": f"<{event.findings_url}|Inspect Findings in DevSecOps Hub>"}
                    ],
                },
            ],
        }

    async def send(self, event: AlertEvent, *, timeout: float = 5.0) -> None:
        resp = await safe_request(
            "POST",
            self.webhook_url,
            json=self.build_payload(event),
            timeout=timeout,
            resolver=self._resolver,
        )
        resp.raise_for_status()


class DiscordNotifier:
    """Sends Discord Embed alerts with dynamic severity/event color coding."""

    provider = "discord"
    COLOR_RED = 0xDC2626
    COLOR_AMBER = 0xD97706
    COLOR_GREEN = 0x16A34A

    def __init__(self, webhook_url: str, *, resolver: ResolverFn = _default_resolver) -> None:
        self.webhook_url = webhook_url.strip()
        self._resolver = resolver

    def _pick_color(self, event: AlertEvent) -> int:
        if event.event_type == "test_alert":
            return self.COLOR_GREEN
        if event.event_type == "sla_breach":
            return self.COLOR_AMBER
        return self.COLOR_RED

    def build_payload(self, event: AlertEvent) -> dict[str, Any]:
        return {
            "embeds": [
                {
                    "title": _sanitize_msg(f"[{event.verdict}] {event.title}", max_len=200),
                    "description": _sanitize_msg(event.summary, max_len=500),
                    "color": self._pick_color(event),
                    "url": event.findings_url,
                    "fields": [
                        {"name": "Workspace", "value": _sanitize_msg(event.workspace_name, max_len=80), "inline": True},
                        {"name": "Service", "value": _sanitize_msg(event.service_name, max_len=80), "inline": True},
                        {"name": "KEV / Critical", "value": f"{event.kev_count} KEV / {event.critical_count} Critical", "inline": True},
                    ],
                }
            ]
        }

    async def send(self, event: AlertEvent, *, timeout: float = 5.0) -> None:
        resp = await safe_request(
            "POST",
            self.webhook_url,
            json=self.build_payload(event),
            timeout=timeout,
            resolver=self._resolver,
        )
        resp.raise_for_status()


class WhatsAppNotifier:
    """Sends sanitized concise WhatsApp alerts via Meta Cloud API or Generic/Fonnte REST webhook."""

    provider = "whatsapp"

    def __init__(
        self,
        *,
        mode: str = "fonnte",
        webhook_url: str = "",
        access_token: str = "",
        phone_number_id: str = "",
        target_phone: str = "",
        resolver: ResolverFn = _default_resolver,
    ) -> None:
        self.mode = (mode or "fonnte").strip().lower()
        self.webhook_url = webhook_url.strip()
        self.access_token = access_token.strip()
        self.phone_number_id = phone_number_id.strip()
        self.target_phone = target_phone.strip()
        self._resolver = resolver

    def build_text(self, event: AlertEvent) -> str:
        return _sanitize_msg(
            f"[DevSecOps Hub | {event.verdict}] {event.title}\n"
            f"Service: {event.service_name} | KEV: {event.kev_count} | Critical: {event.critical_count}\n"
            f"{event.summary}\n"
            f"Inspect: {event.findings_url}",
            max_len=900,
        )

    def build_request(self, event: AlertEvent) -> tuple[str, dict[str, str], dict[str, Any]]:
        text = self.build_text(event)
        if self.mode == "meta_cloud":
            url = self.webhook_url or f"https://graph.facebook.com/v21.0/{self.phone_number_id}/messages"
            headers = {
                "Authorization": f"Bearer {self.access_token}",
                "Content-Type": "application/json",
            }
            payload = {
                "messaging_product": "whatsapp",
                "to": self.target_phone,
                "type": "text",
                "text": {"preview_url": False, "body": text},
            }
            return url, headers, payload

        # Generic / Fonnte REST webhook mode
        url = self.webhook_url or "https://api.fonnte.com/send"
        headers = {"Authorization": self.access_token, "Content-Type": "application/json"}
        payload = {"target": self.target_phone, "message": text}
        return url, headers, payload

    async def send(self, event: AlertEvent, *, timeout: float = 5.0) -> None:
        url, headers, payload = self.build_request(event)
        resp = await safe_request(
            "POST",
            url,
            headers=headers,
            json=payload,
            timeout=timeout,
            resolver=self._resolver,
        )
        resp.raise_for_status()
