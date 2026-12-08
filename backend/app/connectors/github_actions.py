from dataclasses import dataclass
import time
from typing import Any

import jwt

from app.core.ssrf import ResolverFn, _default_resolver, safe_request


@dataclass
class GitHubActionsConfig:
    base_url: str = "https://api.github.com"
    owner: str = ""
    repo: str = ""
    # Auth mode 1: GitHub App
    app_id: str | None = None
    installation_id: str | None = None
    private_key_pem: str | None = None
    # Auth mode 2: Fine-Grained PAT fallback
    token: str | None = None
    allow_private_hosts: list[str] | None = None
    allow_http: bool = False


def build_github_app_jwt(*, app_id: str, private_key_pem: str, now: int | None = None) -> str:
    """Sign a short-lived RS256 GitHub App JWT (max 10 min per GitHub spec)."""
    ts = int(time.time()) if now is None else int(now)
    payload = {
        "iat": ts - 60,
        "exp": ts + 540,
        "iss": str(app_id),
    }
    return jwt.encode(payload, private_key_pem, algorithm="RS256")


class GitHubActionsConnector:
    """Two-way CI/CD connector for GitHub Actions (Cloud & GitHub Enterprise)."""

    provider = "github_actions"

    def __init__(
        self,
        config: GitHubActionsConfig,
        *,
        resolver: ResolverFn = _default_resolver,
    ) -> None:
        self.config = config
        self.api_base = (config.base_url or "https://api.github.com").rstrip("/")
        self._resolver = resolver
        self._cached_install_token: str | None = None
        self._cached_token_exp: float = 0.0

    def _base_headers(self, bearer: str) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {bearer}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "devsecops-hub-connector/1.0",
        }

    async def get_access_token(self, *, timeout: float = 5.0) -> str:
        if self.config.app_id and self.config.installation_id and self.config.private_key_pem:
            if self._cached_install_token and time.time() < self._cached_token_exp - 60:
                return self._cached_install_token
            app_jwt = build_github_app_jwt(
                app_id=self.config.app_id,
                private_key_pem=self.config.private_key_pem,
            )
            url = f"{self.api_base}/app/installations/{self.config.installation_id}/access_tokens"
            resp = await safe_request(
                "POST",
                url,
                headers=self._base_headers(app_jwt),
                allow_private_hosts=self.config.allow_private_hosts,
                allow_http=self.config.allow_http,
                timeout=timeout,
                resolver=self._resolver,
            )
            resp.raise_for_status()
            data = resp.json()
            token = str(data.get("token", "")).strip()
            if not token:
                raise RuntimeError("GitHub App installation token missing in response")
            self._cached_install_token = token
            self._cached_token_exp = time.time() + 3300
            return token
        if self.config.token:
            return self.config.token.strip()
        raise RuntimeError("GitHubActionsConnector requires GitHub App credentials or a Fine-Grained PAT")

    async def test_connection(self, *, timeout: float = 5.0) -> bool:
        token = await self.get_access_token(timeout=timeout)
        if self.config.owner and self.config.repo:
            url = f"{self.api_base}/repos/{self.config.owner}/{self.config.repo}"
        elif self.config.installation_id:
            url = f"{self.api_base}/app/installations/{self.config.installation_id}"
        else:
            url = f"{self.api_base}/user"
        resp = await safe_request(
            "GET",
            url,
            headers=self._base_headers(token),
            allow_private_hosts=self.config.allow_private_hosts,
            allow_http=self.config.allow_http,
            timeout=timeout,
            resolver=self._resolver,
        )
        return resp.status_code == 200

    async def discover_assets(self, *, timeout: float = 10.0) -> list[dict[str, Any]]:
        if not self.config.owner or not self.config.repo:
            raise ValueError("owner and repo are required to discover GitHub Actions workflows")
        token = await self.get_access_token(timeout=timeout)
        url = f"{self.api_base}/repos/{self.config.owner}/{self.config.repo}/actions/workflows"
        resp = await safe_request(
            "GET",
            url,
            headers=self._base_headers(token),
            allow_private_hosts=self.config.allow_private_hosts,
            allow_http=self.config.allow_http,
            timeout=timeout,
            resolver=self._resolver,
        )
        resp.raise_for_status()
        workflows = resp.json().get("workflows") or []
        return [
            {
                "id": wf.get("id"),
                "name": wf.get("name"),
                "path": wf.get("path"),
                "state": wf.get("state"),
            }
            for wf in workflows
            if wf.get("state") == "active"
        ]

    async def trigger_run(
        self,
        *,
        workflow_id: str,
        ref: str = "main",
        inputs: dict[str, Any] | None = None,
        timeout: float = 10.0,
    ) -> dict[str, Any]:
        if not self.config.owner or not self.config.repo:
            raise ValueError("owner and repo are required to trigger a workflow")
        token = await self.get_access_token(timeout=timeout)
        url = (
            f"{self.api_base}/repos/{self.config.owner}/{self.config.repo}"
            f"/actions/workflows/{workflow_id}/dispatches"
        )
        payload: dict[str, Any] = {"ref": ref}
        if inputs:
            payload["inputs"] = inputs
        resp = await safe_request(
            "POST",
            url,
            headers=self._base_headers(token),
            json=payload,
            allow_private_hosts=self.config.allow_private_hosts,
            allow_http=self.config.allow_http,
            timeout=timeout,
            resolver=self._resolver,
        )
        resp.raise_for_status()
        return {
            "dispatched": True,
            "workflow_id": workflow_id,
            "ref": ref,
            "status_code": resp.status_code,
        }

    async def sync_runs(self, *, limit: int = 20, timeout: float = 10.0) -> list[dict[str, Any]]:
        if not self.config.owner or not self.config.repo:
            raise ValueError("owner and repo are required to sync GitHub Actions runs")
        token = await self.get_access_token(timeout=timeout)
        url = (
            f"{self.api_base}/repos/{self.config.owner}/{self.config.repo}"
            f"/actions/runs?per_page={max(1, min(limit, 100))}"
        )
        resp = await safe_request(
            "GET",
            url,
            headers=self._base_headers(token),
            allow_private_hosts=self.config.allow_private_hosts,
            allow_http=self.config.allow_http,
            timeout=timeout,
            resolver=self._resolver,
        )
        resp.raise_for_status()
        runs = resp.json().get("workflow_runs") or []
        return [
            {
                "external_run_id": str(r.get("id", "")),
                "workflow_name": str(r.get("name", "github-actions")),
                "branch": str(r.get("head_branch", "main") or "main"),
                "commit_sha": str(r.get("head_sha", "")),
                "status": str(r.get("status", "completed")),
                "conclusion": r.get("conclusion"),
                "html_url": r.get("html_url"),
                "created_at": r.get("created_at"),
            }
            for r in runs
        ]
