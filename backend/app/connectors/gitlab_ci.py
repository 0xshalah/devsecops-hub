"""Two-way CI/CD connector for GitLab CI (GitLab.com & self-managed GitLab)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

import httpx

from app.core.ssrf import ResolverFn, _default_resolver, safe_request


@dataclass
class GitLabCIConfig:
    base_url: str = "https://gitlab.com"
    project_id: str = ""
    token: str = ""
    allow_private_hosts: list[str] | None = None
    allow_http: bool = False


class ProviderDomainError(RuntimeError):
    """Uniform domain error mapped from provider HTTP / transport failures."""

    def __init__(self, code: str, provider: str, message: str, *, status_code: int | None = None) -> None:
        super().__init__(f"[{provider}:{code}] {message}")
        self.code = code
        self.provider = provider
        self.status_code = status_code


def map_http_error(provider: str, exc: Exception) -> ProviderDomainError:
    if isinstance(exc, httpx.HTTPStatusError):
        sc = exc.response.status_code
        if sc in (401, 403):
            return ProviderDomainError("auth_error", provider, f"Authentication rejected (HTTP {sc})", status_code=sc)
        if sc == 404:
            return ProviderDomainError("not_found", provider, "Provider project or workflow not found", status_code=sc)
        if sc == 429:
            return ProviderDomainError("rate_limited", provider, "Provider API rate limit exceeded", status_code=sc)
        return ProviderDomainError("upstream_error", provider, f"Upstream returned HTTP {sc}", status_code=sc)
    return ProviderDomainError("unreachable", provider, f"Transport error ({type(exc).__name__})")


class GitLabCIConnector:
    """Two-way CI/CD adapter for GitLab CI pipelines."""

    provider = "gitlab"
    contract_version = "v1"

    def __init__(
        self,
        config: GitLabCIConfig,
        *,
        resolver: ResolverFn = _default_resolver,
    ) -> None:
        self.config = config
        self.api_base = (config.base_url or "https://gitlab.com").rstrip("/")
        self._resolver = resolver

    def _headers(self) -> dict[str, str]:
        return {
            "PRIVATE-TOKEN": self.config.token.strip(),
            "Accept": "application/json",
            "User-Agent": "devsecops-hub-connector/1.0",
        }

    def _project_path(self, project_id: str | None = None) -> str:
        pid = (project_id or self.config.project_id or "").strip()
        if not pid:
            raise ValueError("project_id is required for GitLab CI operations")
        return quote(pid, safe="")

    async def test_connection(self, *, timeout: float = 5.0) -> bool:
        pid = self._project_path()
        url = f"{self.api_base}/api/v4/projects/{pid}"
        try:
            resp = await safe_request(
                "GET",
                url,
                headers=self._headers(),
                allow_private_hosts=self.config.allow_private_hosts,
                allow_http=self.config.allow_http,
                timeout=timeout,
                resolver=self._resolver,
            )
            return resp.status_code == 200
        except Exception:
            return False

    async def discover_assets(self, *, timeout: float = 10.0) -> list[dict[str, Any]]:
        pid = self._project_path()
        url = f"{self.api_base}/api/v4/projects/{pid}"
        try:
            resp = await safe_request(
                "GET",
                url,
                headers=self._headers(),
                allow_private_hosts=self.config.allow_private_hosts,
                allow_http=self.config.allow_http,
                timeout=timeout,
                resolver=self._resolver,
            )
            resp.raise_for_status()
        except Exception as exc:
            raise map_http_error(self.provider, exc) from exc
        data = resp.json()
        return [
            {
                "id": str(data.get("id", pid)),
                "name": str(data.get("path_with_namespace") or data.get("name") or pid),
                "path": ".gitlab-ci.yml",
                "state": "active",
            }
        ]

    async def trigger_run(
        self,
        *,
        workflow_id: str | None = None,
        ref: str = "main",
        inputs: dict[str, Any] | None = None,
        timeout: float = 10.0,
    ) -> dict[str, Any]:
        pid = self._project_path(workflow_id or self.config.project_id)
        url = f"{self.api_base}/api/v4/projects/{pid}/pipeline"
        payload: dict[str, Any] = {"ref": ref}
        if inputs:
            payload["variables"] = [{"key": str(k), "value": str(v)} for k, v in inputs.items()]
        try:
            resp = await safe_request(
                "POST",
                url,
                headers=self._headers(),
                json=payload,
                allow_private_hosts=self.config.allow_private_hosts,
                allow_http=self.config.allow_http,
                timeout=timeout,
                resolver=self._resolver,
            )
            resp.raise_for_status()
        except Exception as exc:
            raise map_http_error(self.provider, exc) from exc
        data = resp.json() if resp.content else {}
        return {
            "dispatched": True,
            "provider": self.provider,
            "external_run_id": str(data.get("id", "")),
            "ref": str(data.get("ref", ref)),
            "status_code": resp.status_code,
            "web_url": data.get("web_url"),
        }

    async def sync_runs(self, *, limit: int = 20, timeout: float = 10.0) -> list[dict[str, Any]]:
        pid = self._project_path()
        url = f"{self.api_base}/api/v4/projects/{pid}/pipelines?per_page={max(1, min(limit, 100))}"
        try:
            resp = await safe_request(
                "GET",
                url,
                headers=self._headers(),
                allow_private_hosts=self.config.allow_private_hosts,
                allow_http=self.config.allow_http,
                timeout=timeout,
                resolver=self._resolver,
            )
            resp.raise_for_status()
        except Exception as exc:
            raise map_http_error(self.provider, exc) from exc
        runs = resp.json() if isinstance(resp.json(), list) else []
        return [
            {
                "external_run_id": str(r.get("id", "")),
                "workflow_name": "gitlab-ci",
                "branch": str(r.get("ref", "main") or "main"),
                "commit_sha": str(r.get("sha", "")),
                "status": "completed" if r.get("status") in ("success", "failed", "canceled") else str(r.get("status", "running")),
                "conclusion": r.get("status"),
                "html_url": r.get("web_url"),
                "created_at": r.get("created_at"),
            }
            for r in runs
        ]
