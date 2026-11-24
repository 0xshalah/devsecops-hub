from typing import Any

from app.connectors.base import ExternalRunRef, RunStatusSnapshot
from app.core.config import settings
from app.core.ssrf import safe_request


class JenkinsConnector:
    provider = "jenkins"

    def __init__(
        self,
        base_url: str,
        username: str,
        api_token: str,
        *,
        timeout: float = 15.0,
        allow_http: bool = False,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.auth = (username, api_token)
        self.timeout = timeout
        self.allow_http = allow_http

    async def _request(self, method: str, path: str, **kwargs: Any):
        return await safe_request(
            method,
            f"{self.base_url}{path}",
            allow_private_hosts=settings.private_connector_allowlist,
            allow_http=self.allow_http,
            timeout=self.timeout,
            auth=self.auth,
            **kwargs,
        )

    async def _crumb_headers(self) -> dict[str, str]:
        resp = await self._request("GET", "/crumbIssuer/api/json")
        if resp.status_code == 200:
            data = resp.json()
            return {data["crumbRequestField"]: data["crumb"]}
        return {}

    async def test_connection(self) -> bool:
        resp = await self._request("GET", "/api/json")
        return resp.status_code == 200

    async def trigger_run(self, job_name: str, params: dict[str, str]) -> ExternalRunRef:
        headers = await self._crumb_headers()
        endpoint = "buildWithParameters" if params else "build"
        resp = await self._request("POST", f"/job/{job_name}/{endpoint}", headers=headers, params=params)
        resp.raise_for_status()
        queue_url = resp.headers.get("Location", "")
        queue_id = queue_url.rstrip("/").split("/")[-1] if queue_url else "queued"
        return ExternalRunRef(provider=self.provider, external_run_id=queue_id, queue_url=queue_url or None)

    async def get_run_status(self, job_name: str, build_id: str) -> RunStatusSnapshot:
        resp = await self._request("GET", f"/job/{job_name}/{build_id}/wfapi/describe")
        resp.raise_for_status()
        data = resp.json()
        stages = [
            {"name": s.get("name"), "status": s.get("status"), "duration_ms": s.get("durationMillis", 0)}
            for s in (data.get("stages") or [])
        ]
        return RunStatusSnapshot(status=str(data.get("status") or "UNKNOWN").lower(), stages=stages)

    async def get_stage_logs(self, job_name: str, build_id: str) -> str:
        resp = await self._request("GET", f"/job/{job_name}/{build_id}/consoleText")
        resp.raise_for_status()
        return resp.text[-16000:]
