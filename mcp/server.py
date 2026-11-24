"""DevSecOps Hub Thin-Wrapper MCP Server (Streamable HTTP & stdio).

Strict Zero Control-Plane Bypass:
- Never connects to PostgreSQL directly.
- Forwards every tool call to FastAPI REST API over HTTP using a scoped
  `dsh_mcp_...` Bearer token so RBAC, workspace isolation, anti-IDOR 404,
  and immutable audit logging remain enforced centrally.
"""

from __future__ import annotations

import argparse
import os
from typing import Any

import httpx
from mcp.server.fastmcp import Context, FastMCP

API_BASE_URL = os.environ.get("DEVSECOPS_HUB_API_URL", "http://127.0.0.1:8000").rstrip("/")
ENV_TOKEN = os.environ.get("DEVSECOPS_HUB_TOKEN", "").strip()
ALLOWED_PROPOSED_TRIAGE_STATUSES = frozenset({"in_progress", "resolved"})

mcp = FastMCP(
    name="devsecops-hub",
    instructions=(
        "Thin-wrapper MCP server for DevSecOps Hub. "
        "Use these tools to inspect security posture, findings, SBOM/CVE exposure, "
        "and scan runs, trigger scans, or propose remediation status updates. "
        "Risk acceptance and false-positive approvals require human AppSec/Owner review."
    ),
)


def _resolve_bearer_token(ctx: Context | None) -> str:
    if ctx is not None:
        req_ctx = getattr(ctx, "request_context", None)
        request = getattr(req_ctx, "request", None) if req_ctx is not None else None
        headers = getattr(request, "headers", None) if request is not None else None
        if headers:
            auth_header = headers.get("authorization") or headers.get("Authorization") or ""
            if auth_header.lower().startswith("bearer "):
                token = auth_header.split(" ", 1)[1].strip()
                if token:
                    return token
    if ENV_TOKEN:
        return ENV_TOKEN
    raise ValueError(
        "Missing MCP Bearer token. Pass Authorization: Bearer dsh_mcp_... header "
        "(Streamable HTTP) or set DEVSECOPS_HUB_TOKEN (stdio)."
    )


async def _api_request(
    method: str,
    path: str,
    *,
    ctx: Context | None = None,
    params: dict[str, Any] | None = None,
    json_body: dict[str, Any] | None = None,
) -> dict[str, Any]:
    token = _resolve_bearer_token(ctx)
    url = f"{API_BASE_URL}{path}"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "User-Agent": "devsecops-hub-mcp/1.0",
    }
    async with httpx.AsyncClient(timeout=20.0, follow_redirects=False) as client:
        resp = await client.request(method, url, params=params, json=json_body, headers=headers)
        if resp.status_code >= 400:
            detail = resp.text[:400]
            raise RuntimeError(f"FastAPI returned HTTP {resp.status_code}: {detail}")
        return resp.json()


@mcp.tool()
async def get_overview_kpi(
    window: str = "30d",
    service_id: str | None = None,
    ctx: Context | None = None,
) -> dict[str, Any]:
    """Fetch executive RBVM security posture KPIs (MTTR, Policy Gate pass rate, KEV backlog). Requires mcp:read."""
    params: dict[str, Any] = {"window": window}
    if service_id:
        params["service_id"] = service_id
    return await _api_request("GET", "/api/v1/metrics/overview", ctx=ctx, params=params)


@mcp.tool()
async def list_findings(
    status: str = "open",
    kev_only: bool = False,
    sla_overdue: bool = False,
    q: str | None = None,
    limit: int = 20,
    ctx: Context | None = None,
) -> dict[str, Any]:
    """List prioritized security findings sorted by composite RBVM risk score. Requires mcp:read."""
    params: dict[str, Any] = {
        "status": status,
        "kev_only": kev_only,
        "sla_overdue": sla_overdue,
        "page": 1,
        "page_size": max(1, min(limit, 100)),
    }
    if q:
        params["q"] = q
    return await _api_request("GET", "/api/v1/findings", ctx=ctx, params=params)


@mcp.tool()
async def get_finding_detail(
    finding_id: str,
    ctx: Context | None = None,
) -> dict[str, Any]:
    """Retrieve full finding detail including code location, CVSS/EPSS/KEV breakdown, and remediation hint. Requires mcp:read."""
    return await _api_request("GET", f"/api/v1/findings/{finding_id}", ctx=ctx)


@mcp.tool()
async def search_sbom_cve(
    query: str,
    ecosystem: str | None = None,
    kev_only: bool = False,
    ctx: Context | None = None,
) -> dict[str, Any]:
    """Search packages, PURLs, or CVE IDs across all microservice SBOMs. Requires mcp:read."""
    params: dict[str, Any] = {"q": query, "kev_only": kev_only}
    if ecosystem:
        params["ecosystem"] = ecosystem
    return await _api_request("GET", "/api/v1/sbom/search", ctx=ctx, params=params)


@mcp.tool()
async def list_scan_runs(
    service_id: str | None = None,
    limit: int = 10,
    ctx: Context | None = None,
) -> dict[str, Any]:
    """List recent CI/CD security scan runs and policy gate verdicts. Requires mcp:read."""
    params: dict[str, Any] = {"limit": max(1, min(limit, 100))}
    data = await _api_request("GET", "/api/v1/scan-runs", ctx=ctx, params=params)
    if service_id and isinstance(data.get("items"), list):
        data["items"] = [r for r in data["items"] if r.get("service_id") == service_id]
    return data


@mcp.tool()
async def trigger_scan_run(
    service_id: str,
    branch: str = "main",
    ctx: Context | None = None,
) -> dict[str, Any]:
    """Trigger a scan-only CI security run for a tracked microservice. Requires mcp:trigger."""
    return await _api_request(
        "POST",
        "/api/v1/scan-runs/trigger",
        ctx=ctx,
        json_body={"service_id": service_id, "branch": branch},
    )


@mcp.tool()
async def propose_finding_triage(
    finding_id: str,
    status: str,
    reason: str,
    ctx: Context | None = None,
) -> dict[str, Any]:
    """Propose remediation status (in_progress or resolved) for a finding. Strictly forbids risk_accepted or false_positive. Requires mcp:triage_propose."""
    normalized = status.strip().lower()
    if normalized not in ALLOWED_PROPOSED_TRIAGE_STATUSES:
        raise ValueError(
            "MCP agents may only set status to 'in_progress' or 'resolved'. "
            "'risk_accepted' and 'false_positive' require human AppSec/Owner approval."
        )
    return await _api_request(
        "PATCH",
        f"/api/v1/findings/{finding_id}/triage",
        ctx=ctx,
        json_body={"status": normalized, "triage_reason": reason.strip()[:1000]},
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="DevSecOps Hub Thin-Wrapper MCP Server")
    parser.add_argument(
        "--transport",
        choices=["stdio", "streamable-http"],
        default="stdio",
        help="Transport mode (stdio for local IDE agents, streamable-http for remote HTTP clients)",
    )
    parser.add_argument("--host", default="127.0.0.1", help="Bind host for streamable-http")
    parser.add_argument("--port", type=int, default=8001, help="Bind port for streamable-http")
    args = parser.parse_args()

    if args.transport == "streamable-http":
        mcp.settings.host = args.host
        mcp.settings.port = args.port
        mcp.run(transport="streamable-http")
    else:
        mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
