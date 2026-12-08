"""G4 tests: PII redaction across logs, evidence exports, and notifications + residency/subprocessor docs."""

import json
import logging
from pathlib import Path
from uuid import uuid4

import httpx
import pytest

from app.core.database import get_session_factory
from app.core.pii_redaction import redact_pii
from app.core.request_context import JsonLogFormatter
from app.main import app
from app.models.domain import Finding, Service
from app.notifiers.providers import AlertEvent, DiscordNotifier, SlackNotifier, WhatsAppNotifier
from app.services.in_app_notification_service import emit_workspace_notification
from tests.conftest import DEFAULT_TEST_WS_ID

ROOT_DIR = Path(__file__).resolve().parents[2]
KNOWN_EMAIL = "alice.secret.pii@customer-corp.example"
KNOWN_PHONE = "+1-415-555-0199"
KNOWN_SSN = "123-45-6789"
KNOWN_TOKEN = "dsh_mcp_SuperSecretTokenValue1234567890"


def test_redact_pii_scrubs_known_pii_and_tokens():
    sample = f"Contact {KNOWN_EMAIL} or {KNOWN_PHONE} (SSN {KNOWN_SSN}) using Bearer {KNOWN_TOKEN}"
    redacted = redact_pii(sample)
    assert KNOWN_EMAIL not in redacted
    assert KNOWN_PHONE not in redacted
    assert KNOWN_SSN not in redacted
    assert KNOWN_TOKEN not in redacted
    assert "[redacted-email]" in redacted
    assert "[redacted-phone]" in redacted
    assert "[redacted-id]" in redacted
    assert "[redacted-secret]" in redacted


def test_json_log_formatter_redacts_pii_from_logs():
    formatter = JsonLogFormatter()
    rec = logging.LogRecord(
        name="app.access",
        level=logging.INFO,
        pathname="test.py",
        lineno=1,
        msg="Failed for %s phone %s",
        args=(KNOWN_EMAIL, KNOWN_PHONE),
        exc_info=None,
    )
    rec.dsh = {"route": f"/api/v1/users/{KNOWN_EMAIL}", "actor_type": "human"}
    out = formatter.format(rec)
    assert KNOWN_EMAIL not in out
    assert KNOWN_PHONE not in out


@pytest.mark.asyncio
async def test_evidence_export_and_notifications_redact_known_pii(owner_cookies):
    factory = get_session_factory()
    async with factory() as db:
        svc = Service(
            id=str(uuid4()),
            workspace_id=DEFAULT_TEST_WS_ID,
            name="pii-redaction-svc",
            exposure="internet_facing",
            criticality="critical",
        )
        db.add(svc)
        await db.flush()
        db.add(
            Finding(
                id=str(uuid4()),
                workspace_id=DEFAULT_TEST_WS_ID,
                service_id=svc.id,
                fingerprint=f"fp-pii-{uuid4().hex}",
                rule_id="pii.leak.test",
                title=f"Leak involving {KNOWN_EMAIL} and SSN {KNOWN_SSN}",
                file_path="src/profile.py",
                start_line=42,
                severity="critical",
                cvss_score=9.8,
                epss_score=0.95,
                in_kev=True,
                risk_score=98.0,
                risk_tier="critical",
                priority_band="P0_CRITICAL",
                triage_status="open",
                scanner_name="semgrep",
                category="sast",
            )
        )
        await emit_workspace_notification(
            db,
            workspace_id=DEFAULT_TEST_WS_ID,
            event_type="kev_detected",
            severity="critical",
            title=f"KEV alert for {KNOWN_EMAIL}",
            body=f"Call {KNOWN_PHONE} or check {KNOWN_SSN}",
            commit=False,
        )
        await db.commit()

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
        md_resp = await client.get("/api/v1/evidence/export", params={"format": "markdown", "window": "30d"})
        assert md_resp.status_code == 200
        md_text = md_resp.text
        assert KNOWN_EMAIL not in md_text
        assert KNOWN_SSN not in md_text
        assert "[redacted-email]" in md_text

        notifs = await client.get("/api/v1/notifications")
        assert notifs.status_code == 200
        notif_text = notifs.text
        assert KNOWN_EMAIL not in notif_text
        assert KNOWN_PHONE not in notif_text
        assert KNOWN_SSN not in notif_text

    # Outbound webhook payloads (Slack, Discord, WhatsApp) must also scrub PII
    event = AlertEvent(
        event_type="kev_detected",
        workspace_name="Acme SecOps",
        service_name="pii-redaction-svc",
        title=f"KEV alert for {KNOWN_EMAIL}",
        summary=f"Contact {KNOWN_PHONE} SSN {KNOWN_SSN} token {KNOWN_TOKEN}",
    )
    for notifier in (
        SlackNotifier("https://hooks.slack.com/services/T/B/X"),
        DiscordNotifier("https://discord.com/api/webhooks/1/2"),
    ):
        serialized = json.dumps(notifier.build_payload(event))
        assert KNOWN_EMAIL not in serialized
        assert KNOWN_PHONE not in serialized
        assert KNOWN_SSN not in serialized
        assert KNOWN_TOKEN not in serialized

    wa_text = WhatsAppNotifier(
        mode="generic", webhook_url="https://wa.example.com/send", target_phone="+10000000000"
    ).build_text(event)
    assert KNOWN_EMAIL not in wa_text
    assert KNOWN_PHONE not in wa_text
    assert KNOWN_SSN not in wa_text
    assert KNOWN_TOKEN not in wa_text


def test_residency_and_subprocessor_doc_exists_and_is_complete():
    doc_path = ROOT_DIR / "docs" / "compliance" / "privacy-subprocessors.md"
    assert doc_path.is_file(), f"Missing {doc_path}"
    text = doc_path.read_text(encoding="utf-8")
    for required in ("Subprocessor", "Region", "Data Residency", "InsForge", "CISA", "FIRST", "Transfer"):
        assert required.lower() in text.lower(), f"Missing '{required}' in privacy-subprocessors.md"
    assert KNOWN_EMAIL not in text
