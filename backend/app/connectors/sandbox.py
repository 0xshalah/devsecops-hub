"""Deterministic local Sandbox CI connector (N4). Never makes external HTTP calls."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4


@dataclass(frozen=True)
class SandboxConnectorConfig:
    display_name: str = "Local Sandbox CI"
    workspace_id: str | None = None


class SandboxConnector:
    contract_version = "v1"
    provider = "sandbox"

    def __init__(self, config: SandboxConnectorConfig | None = None) -> None:
        self.config = config or SandboxConnectorConfig()

    async def test_connection(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "contract_version": self.contract_version,
            "status": "healthy",
            "sandbox": True,
            "display_name": self.config.display_name,
        }

    async def discover_assets(self) -> list[dict[str, Any]]:
        return [
            {
                "id": "sandbox/payments-api",
                "name": "sandbox/payments-api",
                "default_branch": "main",
                "provider": self.provider,
                "sandbox": True,
            },
            {
                "id": "sandbox/auth-gateway",
                "name": "sandbox/auth-gateway",
                "default_branch": "main",
                "provider": self.provider,
                "sandbox": True,
            },
        ]

    async def trigger_run(
        self,
        *,
        ref: str = "main",
        variables: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        run_id = f"sbx-{uuid4().hex[:12]}"
        return {
            "provider": self.provider,
            "external_run_id": run_id,
            "ref": ref,
            "status": "queued",
            "sandbox": True,
            "variables_count": len(variables or {}),
            "queued_at": datetime.now(timezone.utc).isoformat(),
        }

    async def sync_runs(self, *, limit: int = 10) -> list[dict[str, Any]]:
        count = max(1, min(limit, 5))
        now = datetime.now(timezone.utc).isoformat()
        return [
            {
                "provider": self.provider,
                "external_run_id": f"sbx-run-{idx}",
                "status": "completed",
                "branch": "main",
                "commit_sha": f"sandbox0000000{idx}",
                "completed_at": now,
                "sandbox": True,
            }
            for idx in range(1, count + 1)
        ]
