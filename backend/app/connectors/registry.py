"""Versioned CI provider adapter registry with uniform domain error mapping."""

from __future__ import annotations

from typing import Any

from app.connectors.github_actions import GitHubActionsConfig, GitHubActionsConnector
from app.connectors.gitlab_ci import GitLabCIConfig, GitLabCIConnector, ProviderDomainError, map_http_error
from app.connectors.jenkins import JenkinsConnector
from app.connectors.sandbox import SandboxConnector, SandboxConnectorConfig
from app.core.ssrf import ResolverFn, _default_resolver

CONTRACT_VERSION = "v1"


def build_provider_adapter(
    provider: str,
    config: dict[str, Any],
    *,
    resolver: ResolverFn = _default_resolver,
) -> Any:
    key = (provider or "").strip().lower()
    if key in ("github", "github_actions"):
        return GitHubActionsConnector(
            GitHubActionsConfig(
                base_url=str(config.get("base_url") or "https://api.github.com"),
                owner=str(config.get("owner") or ""),
                repo=str(config.get("repo") or ""),
                app_id=config.get("app_id"),
                installation_id=config.get("installation_id"),
                private_key_pem=config.get("private_key_pem"),
                token=config.get("token"),
                allow_private_hosts=config.get("allow_private_hosts"),
                allow_http=bool(config.get("allow_http", False)),
            ),
            resolver=resolver,
        )
    if key in ("gitlab", "gitlab_ci"):
        return GitLabCIConnector(
            GitLabCIConfig(
                base_url=str(config.get("base_url") or "https://gitlab.com"),
                project_id=str(config.get("project_id") or ""),
                token=str(config.get("token") or ""),
                allow_private_hosts=config.get("allow_private_hosts"),
                allow_http=bool(config.get("allow_http", False)),
            ),
            resolver=resolver,
        )
    if key == "jenkins":
        return JenkinsConnector(
            base_url=str(config.get("base_url") or ""),
            username=str(config.get("username") or ""),
            api_token=str(config.get("api_token") or config.get("token") or ""),
        )
    if key == "sandbox":
        return SandboxConnector(
            SandboxConnectorConfig(
                display_name=str(config.get("display_name") or "Local Sandbox CI"),
                workspace_id=config.get("workspace_id"),
            )
        )
    raise ProviderDomainError("unsupported_provider", key or "unknown", f"Unsupported CI provider: {provider}")


__all__ = [
    "CONTRACT_VERSION",
    "ProviderDomainError",
    "build_provider_adapter",
    "map_http_error",
]
