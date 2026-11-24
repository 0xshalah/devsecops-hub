from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class ExternalRunRef:
    provider: str
    external_run_id: str
    queue_url: str | None = None


@dataclass(frozen=True)
class RunStatusSnapshot:
    status: str
    stages: list[dict[str, Any]]


class BaseConnector(Protocol):
    provider: str

    async def test_connection(self) -> bool: ...


class CIConnector(BaseConnector, Protocol):
    async def trigger_run(self, job_name: str, params: dict[str, str]) -> ExternalRunRef: ...
    async def get_run_status(self, job_name: str, build_id: str) -> RunStatusSnapshot: ...
    async def get_stage_logs(self, job_name: str, build_id: str) -> str: ...


class SCMConnector(BaseConnector, Protocol):
    async def discover_services(self) -> list[dict[str, Any]]: ...
    async def sync_codeowners(self, repo_full_name: str) -> dict[str, list[str]]: ...
    async def post_check_run(self, repo_full_name: str, commit_sha: str, summary: dict[str, Any]) -> str: ...


class OutboundNotifier(BaseConnector, Protocol):
    async def send_alert(self, payload: dict[str, Any]) -> bool: ...
