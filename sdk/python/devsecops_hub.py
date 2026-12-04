"""Minimal stdlib-only DevSecOps Hub API client.

This is deliberately small: health, status, findings, and SARIF ingest. It is the contract example
used by the docs, not a generated SDK.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any


class DevSecOpsHubError(RuntimeError):
    def __init__(self, status: int, body: str) -> None:
        super().__init__(f"HTTP {status}: {body[:300]}")
        self.status = status
        self.body = body


class Client:
    def __init__(self, base_url: str = "http://127.0.0.1:8000", *, token: str | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.token = token

    def _request(self, path: str, *, method: str = "GET", payload: dict[str, Any] | None = None) -> Any:
        headers = {"Accept": "application/json"}
        data = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(payload).encode("utf-8")
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        request = urllib.request.Request(
            f"{self.base_url}{path}", data=data, headers=headers, method=method
        )
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                raw = response.read()
                return json.loads(raw) if raw else None
        except urllib.error.HTTPError as exc:
            raise DevSecOpsHubError(exc.code, exc.read().decode("utf-8", "replace")) from exc

    def health(self) -> dict[str, Any]:
        return self._request("/health")

    def status(self) -> dict[str, Any]:
        return self._request("/api/v1/status")

    def findings(self, *, page: int = 1, page_size: int = 20) -> dict[str, Any]:
        return self._request(f"/api/v1/findings?page={page}&page_size={page_size}")

    def ingest_sarif(self, *, service_name: str, sarif: dict[str, Any]) -> dict[str, Any]:
        return self._request(
            "/api/v1/ingest/sarif",
            method="POST",
            payload={"service_name": service_name, "sarif": sarif},
        )
