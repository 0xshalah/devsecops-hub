"""Regression guard for the realtime notification ping.

A production incident class we hit while running the stack end to end: `_broadcast_realtime_ping`
read a non-existent setting attribute (`insforge_base_url`), which raised AttributeError on every
SARIF ingest and turned a successful ingest into an HTTP 500. The ping is best-effort, so it must
never raise, whatever the InsForge configuration looks like.
"""

import pytest

from app.core.config import settings
from app.services.in_app_notification_service import _broadcast_realtime_ping


@pytest.mark.asyncio
async def test_broadcast_ping_is_noop_without_service_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "insforge_url", "https://example.insforge.app", raising=False)
    monkeypatch.setattr(settings, "insforge_service_key", "", raising=False)
    monkeypatch.setattr(settings, "insforge_service_role_key", "", raising=False)

    # Must return quietly, not raise.
    await _broadcast_realtime_ping("ws-1", {"id": "n-1", "severity": "critical"})


@pytest.mark.asyncio
async def test_broadcast_ping_handles_unset_base_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "insforge_url", "", raising=False)
    monkeypatch.setattr(settings, "insforge_service_key", "service-key", raising=False)

    await _broadcast_realtime_ping("ws-1", {"id": "n-1", "severity": "info"})


@pytest.mark.asyncio
async def test_broadcast_ping_swallows_transport_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "insforge_url", "https://example.insforge.app", raising=False)
    monkeypatch.setattr(settings, "insforge_service_key", "service-key", raising=False)

    import httpx

    class _BoomClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc) -> None:
            return None

        async def post(self, *args, **kwargs):
            raise httpx.ConnectError("boom")

    monkeypatch.setattr(httpx, "AsyncClient", _BoomClient)

    await _broadcast_realtime_ping("ws-1", {"id": "n-1", "severity": "warning"})
