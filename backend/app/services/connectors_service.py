import base64
import re
from dataclasses import dataclass
from datetime import timedelta
from typing import Any
from urllib.parse import quote, urlencode, urlsplit
from uuid import uuid4

import httpx
from fastapi import HTTPException
from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.connectors.sandbox import SandboxConnector, SandboxConnectorConfig
from app.core.config import settings
from app.core.crypto import mask_secret
from app.core.rate_limit import enforce_provider_rate_limit
from app.core.ssrf import SSRFBlockedError, safe_request, validate_jenkins_queue_redirect
from app.models.domain import CIBuild, CIConnection
from app.services.audit_service import append_audit_log
from app.services.settings_service import (
    HEALTH_TIMEOUT_SECONDS,
    SYNC_COOLDOWN_SECONDS,
    get_credential_cipher,
    get_or_create_workspace_settings,
    remaining_sync_cooldown,
    sanitize_connector_error,
    utcnow,
)


def resolve_effective_allowlist(ws_hosts: list[str] | None) -> list[str]:
    """Merge workspace private connector allowlist with host-level ALLOW_PRIVATE_CONNECTOR_HOSTS."""
    merged: list[str] = []
    seen: set[str] = set()
    for raw in [*(ws_hosts or []), *settings.private_connector_allowlist]:
        item = str(raw or "").strip()
        key = item.lower()
        if item and key not in seen:
            seen.add(key)
            merged.append(item)
    return merged


def build_jenkins_auth_headers(row: CIConnection) -> dict[str, str]:
    """Return Basic auth headers for a stored Jenkins connector, or empty dict if unparseable."""
    if row.provider != "jenkins" or not row.credentials_ciphertext:
        return {}
    try:
        secret = _decrypt_connector_secret(row)
        user, token = parse_jenkins_credentials(secret)
    except Exception:  # noqa: BLE001 - best-effort header construction for probes
        return {}
    basic = base64.b64encode(f"{user}:{token}".encode("utf-8")).decode("ascii")
    return {"Authorization": f"Basic {basic}"}


def _mask_connector_token(row: CIConnection) -> str:
    if not row.credentials_ciphertext:
        return ""
    try:
        plain = get_credential_cipher().decrypt(
            row.credentials_ciphertext,
            workspace_id=row.workspace_id,
            connector_id=row.id,
        )
        return mask_secret(plain)
    except Exception:
        return "****"


def serialize_connector(row: CIConnection) -> dict[str, Any]:
    return {
        "id": row.id,
        "provider": row.provider,
        "name": row.display_name,
        "base_url": row.base_url,
        "token_masked": _mask_connector_token(row),
        "health_status": row.last_health_status,
        "last_synced_at": row.last_sync_at.isoformat() if row.last_sync_at else None,
        "last_webhook_at": row.last_webhook_at.isoformat() if row.last_webhook_at else None,
        "last_error_sanitized": row.last_error_sanitized,
        "job_name": (row.config_json or {}).get("job_name"),
        "environment": row.environment,
        "priority": row.priority,
        "is_default": row.is_default,
        "timeout_seconds": row.timeout_seconds,
    }


async def list_connectors(db: AsyncSession, workspace_id: str) -> list[dict[str, Any]]:
    stmt = (
        select(CIConnection)
        .where(
            CIConnection.workspace_id == workspace_id,
            CIConnection.deleted_at.is_(None),
        )
        .order_by(CIConnection.created_at.desc())
    )
    rows = (await db.execute(stmt)).scalars().all()
    return [serialize_connector(r) for r in rows]


async def query_connectors(
    db: AsyncSession,
    workspace_id: str,
    *,
    health: str | None = None,
    provider: str | None = None,
    q: str | None = None,
    page: int = 1,
    page_size: int = 50,
) -> dict[str, Any]:
    """Filtered, counted connector list. Health is the stored probe result, not a live check."""
    conditions = [
        CIConnection.workspace_id == workspace_id,
        CIConnection.deleted_at.is_(None),
    ]
    if health:
        conditions.append(CIConnection.last_health_status == health)
    if provider:
        conditions.append(CIConnection.provider == provider)
    if q:
        like = f"%{q}%"
        conditions.append(
            or_(
                CIConnection.display_name.ilike(like),
                CIConnection.base_url.ilike(like),
                CIConnection.provider.ilike(like),
            )
        )
    total = int((await db.execute(select(func.count(CIConnection.id)).where(*conditions))).scalar() or 0)
    stmt = (
        select(CIConnection)
        .where(*conditions)
        .order_by(CIConnection.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = (await db.execute(stmt)).scalars().all()
    return {
        "items": [serialize_connector(r) for r in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


async def get_connector_or_404(db: AsyncSession, workspace_id: str, connector_id: str) -> CIConnection:
    stmt = select(CIConnection).where(
        CIConnection.id == connector_id,
        CIConnection.workspace_id == workspace_id,
        CIConnection.deleted_at.is_(None),
    )
    row = (await db.execute(stmt)).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Connector not found")
    return row


async def create_connector(
    db: AsyncSession,
    *,
    workspace_id: str,
    provider: str,
    name: str,
    base_url: str,
    api_token: str,
    actor_id: str | None,
    actor_email: str | None,
    environment: str = "cloud",
    priority: int = 100,
    is_default: bool = False,
    timeout_seconds: int = 10,
) -> dict[str, Any]:
    connector_id = str(uuid4())
    ciphertext = get_credential_cipher().encrypt(
        api_token or "",
        workspace_id=workspace_id,
        connector_id=connector_id,
    )
    now = utcnow()
    if is_default:
        await db.execute(
            update(CIConnection)
            .where(
                CIConnection.workspace_id == workspace_id,
                CIConnection.is_default.is_(True),
            )
            .values(is_default=False)
        )
    row = CIConnection(
        id=connector_id,
        workspace_id=workspace_id,
        provider=provider,
        display_name=name.strip(),
        base_url=base_url.strip(),
        credentials_ciphertext=ciphertext,
        environment=environment,
        priority=priority,
        is_default=is_default,
        timeout_seconds=timeout_seconds,
        last_health_status="unknown",
        created_at=now,
        updated_at=now,
    )
    db.add(row)
    append_audit_log(
        db,
        workspace_id=workspace_id,
        action="connector.created",
        resource_type="ci_connection",
        resource_id=connector_id,
        actor_id=actor_id,
        actor_email=actor_email,
        metadata={"provider": provider, "name": name.strip()},
    )
    await db.commit()
    await db.refresh(row)
    return serialize_connector(row)


async def delete_connector(
    db: AsyncSession,
    *,
    workspace_id: str,
    connector_id: str,
    actor_id: str | None,
    actor_email: str | None,
) -> dict[str, str]:
    row = await get_connector_or_404(db, workspace_id, connector_id)
    row.deleted_at = utcnow()
    row.deleted_by = actor_id
    row.delete_reason = "archived from connectors page"
    row.is_default = False
    row.updated_at = utcnow()
    append_audit_log(
        db,
        workspace_id=workspace_id,
        action="connector.archived",
        resource_type="ci_connection",
        resource_id=connector_id,
        actor_id=actor_id,
        actor_email=actor_email,
        metadata={"provider": row.provider, "name": row.display_name},
    )
    await db.commit()
    return {"status": "archived", "connector_id": connector_id}


async def test_connector_health(
    db: AsyncSession,
    *,
    workspace_id: str,
    connector_id: str,
    actor_id: str | None,
    actor_email: str | None,
    timeout_seconds: float = HEALTH_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    row = await get_connector_or_404(db, workspace_id, connector_id)
    enforce_provider_rate_limit(workspace_id=workspace_id, provider=row.provider)
    ws_settings = await get_or_create_workspace_settings(db, workspace_id, commit=False)
    allowlist = resolve_effective_allowlist(ws_settings.allow_private_connector_hosts)

    if row.provider == "sandbox":
        sbx = SandboxConnector(SandboxConnectorConfig(display_name=row.display_name, workspace_id=workspace_id))
        sbx_res = await sbx.test_connection()
        health_status, err_msg = str(sbx_res.get("status") or "healthy"), None
    else:
        probe_url = (
            f"{row.base_url.rstrip('/')}/api/json?tree=mode"
            if row.provider == "jenkins"
            else row.base_url
        )
        allow_http = _private_http_allowed(probe_url, allowlist)
        probe_headers = build_jenkins_auth_headers(row) if row.provider == "jenkins" else {}
        try:
            resp = await safe_request(
                "GET",
                probe_url,
                allow_private_hosts=allowlist,
                allow_http=allow_http,
                headers=probe_headers or None,
                timeout=timeout_seconds,
            )
            if resp.status_code in {401, 403}:
                health_status, err_msg = "auth_error", f"Authentication failed (HTTP {resp.status_code})"
            elif 200 <= resp.status_code < 400:
                health_status, err_msg = "healthy", None
            else:
                health_status, err_msg = "degraded", f"Upstream returned HTTP {resp.status_code}"
        except Exception as exc:
            health_status, err_msg = sanitize_connector_error(exc)

    now = utcnow()
    row.last_health_status = health_status
    row.last_health_checked_at = now
    row.last_error_sanitized = err_msg
    row.updated_at = now

    append_audit_log(
        db,
        workspace_id=workspace_id,
        action="connector.tested",
        resource_type="ci_connection",
        resource_id=connector_id,
        actor_id=actor_id,
        actor_email=actor_email,
        metadata={"health_status": health_status},
    )
    await db.commit()
    return {
        "connector_id": row.id,
        "health_status": row.last_health_status,
        "last_error_sanitized": row.last_error_sanitized,
    }


async def probe_connector_config(
    db: AsyncSession,
    *,
    workspace_id: str,
    provider: str,
    base_url: str,
    api_token: str,
    connector_id: str | None = None,
    include_jobs: bool = False,
    timeout_seconds: float = HEALTH_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    """Validate an unsaved connector and optionally list Jenkins jobs.

    Never persists the secret or writes an audit row; this is a read-only preflight.
    """
    secret = (api_token or "").strip()
    row: CIConnection | None = None
    if not secret and connector_id:
        row = await get_connector_or_404(db, workspace_id, connector_id)
        try:
            secret = _decrypt_connector_secret(row)
        except Exception:
            secret = ""

    ws_settings = await get_or_create_workspace_settings(db, workspace_id, commit=False)
    allowlist = resolve_effective_allowlist(ws_settings.allow_private_connector_hosts)
    base = (base_url or "").rstrip("/")
    if not base:
        raise HTTPException(status_code=400, detail="Connector URL is required")

    headers: dict[str, str] = {}
    path = ""
    if provider == "jenkins":
        if secret:
            try:
                user, token = parse_jenkins_credentials(secret)
            except HTTPException as exc:
                return {
                    "health_status": "auth_error",
                    "status_code": None,
                    "error": str(exc.detail),
                    "jobs": [],
                }
            headers["Authorization"] = "Basic " + base64.b64encode(
                f"{user}:{token}".encode("utf-8")
            ).decode("ascii")
        path = "/api/json?tree=jobs[name]"
    elif provider == "github_actions":
        if secret:
            headers["Authorization"] = f"Bearer {secret}"
        path = "/user"
    elif provider == "gitlab":
        if secret:
            headers["PRIVATE-TOKEN"] = secret
        path = "/api/v4/user"
    else:
        if secret:
            headers["Authorization"] = f"Bearer {secret}"

    allow_http = _private_http_allowed(f"{base}/", allowlist)
    try:
        resp = await safe_request(
            "GET",
            f"{base}{path}",
            allow_private_hosts=allowlist,
            allow_http=allow_http,
            timeout=timeout_seconds,
            headers=headers,
        )
    except Exception as exc:
        status, message = sanitize_connector_error(exc)
        return {"health_status": status, "status_code": None, "error": message, "jobs": []}

    if resp.status_code in {401, 403}:
        health_status = "auth_error"
        error = f"Authentication failed (HTTP {resp.status_code})"
    elif 200 <= resp.status_code < 400:
        health_status = "healthy"
        error = None
    else:
        health_status = "degraded"
        error = f"Upstream returned HTTP {resp.status_code}"

    jobs: list[str] = []
    if include_jobs and provider == "jenkins" and health_status == "healthy":
        try:
            payload = resp.json()
        except Exception:
            payload = {}
        for item in payload.get("jobs", []) if isinstance(payload, dict) else []:
            if isinstance(item, dict) and isinstance(item.get("name"), str):
                name = item["name"].strip()
                if name and len(name) <= 200:
                    jobs.append(name)
        jobs = jobs[:100]

    return {
        "health_status": health_status,
        "status_code": resp.status_code,
        "error": error,
        "jenkins_version": resp.headers.get("X-Jenkins"),
        "jobs": jobs,
    }


async def request_connector_sync(
    db: AsyncSession,
    *,
    workspace_id: str,
    connector_id: str,
    actor_id: str | None,
    actor_email: str | None,
    cooldown_seconds: int = SYNC_COOLDOWN_SECONDS,
) -> dict[str, Any]:
    row = await get_connector_or_404(db, workspace_id, connector_id)
    now = utcnow()
    cutoff = now - timedelta(seconds=cooldown_seconds)

    # Atomic cooldown check-and-set in SQL to prevent concurrent sync race conditions
    stmt = (
        update(CIConnection)
        .where(
            CIConnection.id == connector_id,
            CIConnection.workspace_id == workspace_id,
            or_(
                CIConnection.last_sync_requested_at.is_(None),
                CIConnection.last_sync_requested_at <= cutoff,
            ),
        )
        .values(last_sync_requested_at=now, updated_at=now)
        .returning(CIConnection.id)
        # The row may already sit in the identity map with a naive timestamp (SQLite and other
        # drivers return naive datetimes), which makes the default "evaluate" sync raise TypeError
        # before the 429 below is produced. The SQL WHERE clause alone decides the claim.
        .execution_options(synchronize_session=False)
    )
    claimed = (await db.execute(stmt)).scalar_one_or_none()
    if claimed is None:
        await db.refresh(row)
        wait_sec = remaining_sync_cooldown(
            row.last_sync_requested_at,
            cooldown_seconds=cooldown_seconds,
            now=now,
        )
        raise HTTPException(
            status_code=429,
            detail=f"Sync cooldown active; retry in {wait_sec}s",
            headers={"Retry-After": str(wait_sec)},
        )

    append_audit_log(
        db,
        workspace_id=workspace_id,
        action="connector.sync_requested",
        resource_type="ci_connection",
        resource_id=connector_id,
        actor_id=actor_id,
        actor_email=actor_email,
        metadata={"mode": "read_only_metadata_sync"},
    )
    await db.commit()
    return {
        "connector_id": row.id,
        "status": "queued",
        "mode": "read_only_metadata_sync",
        "cooldown_seconds": cooldown_seconds,
    }


TRIGGER_TIMEOUT_SECONDS = 10.0
# First character must be alphanumeric/underscore/hyphen: rejects "." and ".." path segments.
_JENKINS_JOB_SEGMENT_RE = re.compile(r"^[A-Za-z0-9_-][A-Za-z0-9._ -]{0,119}$")
_MAX_JOB_SEGMENTS = 3


@dataclass(frozen=True)
class AttemptResult:
    """Outcome of one Jenkins target attempt. `unknown` means the request may have landed."""

    status: str
    http_status: int | None = None
    queue_url: str | None = None
    error: str | None = None


def _decrypt_connector_secret(row: CIConnection) -> str:
    """Plaintext credentials for outbound calls. Never log or return this value."""
    if not row.credentials_ciphertext:
        return ""
    return get_credential_cipher().decrypt(
        row.credentials_ciphertext,
        workspace_id=row.workspace_id,
        connector_id=row.id,
    )


def parse_jenkins_credentials(raw: str) -> tuple[str, str]:
    """Jenkins API auth is HTTP Basic, and the connector stores a single secret column.

    Convention: the stored secret is `username:apiToken`.
    """
    value = (raw or "").strip()
    if ":" not in value:
        raise HTTPException(
            status_code=400,
            detail="Jenkins credentials must use the 'username:apiToken' format",
        )
    user, token = value.split(":", 1)
    user, token = user.strip(), token.strip()
    if not user or not token:
        raise HTTPException(
            status_code=400,
            detail="Jenkins credentials must use the 'username:apiToken' format",
        )
    return user, token


def jenkins_job_path(job_name: str) -> str:
    """Build /job/<seg>[/job/<seg>] from a user supplied job name (folder jobs allowed)."""
    segments = [part.strip() for part in (job_name or "").split("/") if part.strip()]
    if not segments or len(segments) > _MAX_JOB_SEGMENTS:
        raise HTTPException(status_code=400, detail="Invalid Jenkins job name")
    for segment in segments:
        if segment in {".", ".."} or not _JENKINS_JOB_SEGMENT_RE.fullmatch(segment):
            raise HTTPException(status_code=400, detail="Invalid Jenkins job name")
    return "".join(f"/job/{quote(segment, safe='')}" for segment in segments)


def _private_http_allowed(url: str, allowlist: list[str]) -> bool:
    """Plain http is only tolerated for allowlisted private hosts (e.g. a laptop Jenkins)."""
    parts = urlsplit(url)
    if parts.scheme != "http":
        return False
    host = (parts.hostname or "").strip().lower()
    return host in {entry.strip().lower() for entry in allowlist if entry.strip()}


async def _fetch_jenkins_crumb(
    base_url: str,
    *,
    allowlist: list[str],
    allow_http: bool,
    headers: dict[str, str],
    timeout_seconds: float,
    client: httpx.AsyncClient | None = None,
) -> tuple[str, str] | None:
    """Some Jenkins controllers require a CSRF crumb for POST requests."""
    try:
        resp = await safe_request(
            "GET",
            f"{base_url}/crumbIssuer/api/json",
            allow_private_hosts=allowlist,
            allow_http=allow_http,
            timeout=timeout_seconds,
            headers=headers,
            client=client,
        )
        if resp.status_code != 200:
            return None
        data = resp.json()
        field = data.get("crumbRequestField")
        crumb = data.get("crumb")
        if isinstance(field, str) and isinstance(crumb, str) and field and crumb:
            return field, crumb
    except Exception:  # noqa: BLE001 - crumb support is best effort
        return None
    return None


async def _post_jenkins_build(
    client: httpx.AsyncClient,
    *,
    base_url: str,
    job_path: str,
    allowlist: list[str],
    allow_http: bool,
    headers: dict[str, str],
    timeout_seconds: float,
    parameters: dict[str, str] | None = None,
) -> httpx.Response:
    """POST a build to Jenkins with the CSRF crumb of the same session.

    Jenkins binds a crumb to the session that requested it, so the crumb GET and the build POST must
    share one client. Parameterized jobs reject `/build` with "Nothing is submitted", so that gets one
    retry against `/buildWithParameters` (which applies the job's default parameters). When explicit
    parameters are supplied, only `buildWithParameters` is used.
    """
    if parameters:
        build_url = f"{base_url}{job_path}/buildWithParameters?{urlencode(parameters)}"
    else:
        build_url = f"{base_url}{job_path}/build"

    async def once(auth_headers: dict[str, str]) -> httpx.Response:
        resp = await safe_request(
            "POST",
            build_url,
            allow_private_hosts=allowlist,
            allow_http=allow_http,
            allow_3xx_response=True,
            timeout=timeout_seconds,
            headers=auth_headers,
            client=client,
        )
        if not parameters and resp.status_code == 400 and "nothing is submitted" in resp.text.lower():
            resp = await safe_request(
                "POST",
                f"{base_url}{job_path}/buildWithParameters",
                allow_private_hosts=allowlist,
                allow_http=allow_http,
                allow_3xx_response=True,
                timeout=timeout_seconds,
                headers=auth_headers,
                client=client,
            )
        return resp

    resp = await once(headers)
    if resp.status_code == 403:
        crumb = await _fetch_jenkins_crumb(
            base_url,
            allowlist=allowlist,
            allow_http=allow_http,
            headers=headers,
            timeout_seconds=timeout_seconds,
            client=client,
        )
        if crumb is not None:
            resp = await once({**headers, crumb[0]: crumb[1]})
    return resp


async def attempt_jenkins_trigger(
    row: CIConnection,
    job_name: str,
    *,
    allowlist: list[str],
    timeout_seconds: float,
    parameters: dict[str, str] | None = None,
) -> AttemptResult:
    """Try exactly one Jenkins target. Never retry here: the caller decides whether failover is safe."""
    requested = (job_name or "").strip()
    try:
        job_path = jenkins_job_path(requested)
    except HTTPException as exc:
        return AttemptResult(status="failed", error=str(exc.detail))

    try:
        user, token = parse_jenkins_credentials(_decrypt_connector_secret(row))
    except HTTPException as exc:
        return AttemptResult(status="failed", error=str(exc.detail))

    basic = base64.b64encode(f"{user}:{token}".encode("utf-8")).decode("ascii")
    base_url = row.base_url.rstrip("/")
    allow_http = _private_http_allowed(f"{base_url}{job_path}/build", allowlist)
    auth_headers = {"Authorization": f"Basic {basic}"}

    try:
        async with httpx.AsyncClient(timeout=timeout_seconds, follow_redirects=False) as client:
            crumb = await _fetch_jenkins_crumb(
                base_url,
                allowlist=allowlist,
                allow_http=allow_http,
                headers=auth_headers,
                timeout_seconds=timeout_seconds,
                client=client,
            )
            request_headers = {**auth_headers, **({crumb[0]: crumb[1]} if crumb else {})}
            resp = await _post_jenkins_build(
                client,
                base_url=base_url,
                job_path=job_path,
                allowlist=allowlist,
                allow_http=allow_http,
                headers=request_headers,
                timeout_seconds=timeout_seconds,
                parameters=parameters,
            )
    except SSRFBlockedError:
        return AttemptResult(
            status="blocked",
            error="Jenkins URL is blocked by the SSRF policy (add its host to the private allowlist)",
        )
    except httpx.ConnectTimeout:
        return AttemptResult(status="failed", error="Connection to Jenkins timed out")
    except (httpx.ReadTimeout, httpx.WriteTimeout, httpx.PoolTimeout):
        return AttemptResult(
            status="unknown",
            error="Timeout after the request was sent; the build state is unknown",
        )
    except httpx.ConnectError:
        return AttemptResult(status="failed", error="Could not connect to Jenkins")
    except Exception as exc:  # noqa: BLE001 - sanitized below
        return AttemptResult(status="failed", error=sanitize_connector_error(exc)[1])

    status_code = resp.status_code
    if 200 <= status_code < 300:
        queue_url = resp.headers.get("Location") or resp.headers.get("location")
        return AttemptResult(status="queued", http_status=status_code, queue_url=queue_url)
    if status_code in {302, 303}:
        raw_location = resp.headers.get("Location") or resp.headers.get("location")
        validated_queue = validate_jenkins_queue_redirect(base_url, raw_location)
        if validated_queue is not None:
            return AttemptResult(status="queued", http_status=status_code, queue_url=validated_queue)
        return AttemptResult(
            status="blocked",
            http_status=status_code,
            error="Jenkins redirect blocked by the SSRF policy",
        )
    if 300 <= status_code < 400:
        return AttemptResult(
            status="blocked",
            http_status=status_code,
            error="Jenkins redirect blocked by the SSRF policy",
        )
    if status_code in {401, 403}:
        return AttemptResult(
            status="failed",
            http_status=status_code,
            error=f"Jenkins rejected the stored credentials (HTTP {status_code})",
        )
    if status_code == 404:
        return AttemptResult(
            status="failed",
            http_status=status_code,
            error=f"Jenkins job not found: {requested}",
        )
    return AttemptResult(
        status="failed",
        http_status=status_code,
        error=f"Jenkins returned HTTP {status_code}",
    )


async def trigger_connector_build(
    db: AsyncSession,
    *,
    workspace_id: str,
    connector_id: str,
    job_name: str | None,
    actor_id: str | None,
    actor_email: str | None,
    timeout_seconds: float = TRIGGER_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    """Queue a Jenkins job on one explicit connector. Kept for API compatibility."""
    row = await get_connector_or_404(db, workspace_id, connector_id)
    if row.provider != "jenkins":
        raise HTTPException(
            status_code=400,
            detail=f"Triggering builds is only supported for Jenkins connectors (provider={row.provider})",
        )

    config = dict(row.config_json or {})
    requested = (job_name or config.get("job_name") or row.display_name or "").strip()
    if not requested:
        raise HTTPException(status_code=400, detail="A Jenkins job name is required")

    ws_settings = await get_or_create_workspace_settings(db, workspace_id, commit=False)
    allowlist = resolve_effective_allowlist(ws_settings.allow_private_connector_hosts)
    result = await attempt_jenkins_trigger(
        row,
        requested,
        allowlist=allowlist,
        timeout_seconds=timeout_seconds,
        parameters=None,
    )

    now = utcnow()
    row.last_health_status = "healthy" if result.status == "queued" else "degraded"
    row.last_health_checked_at = now
    row.last_error_sanitized = result.error
    row.updated_at = now
    if config.get("job_name") != requested and result.http_status != 404:
        config["job_name"] = requested
        row.config_json = config

    build_id: str | None = None
    if result.status == "queued":
        from app.services.jenkins_builds import parse_queue_id

        build_row = CIBuild(
            workspace_id=workspace_id,
            connector_id=row.id,
            job_name=requested,
            queue_id=parse_queue_id(result.queue_url),
            queue_url=result.queue_url,
            queue_reason="Queued on Jenkins controller",
            status="queued",
            created_by=actor_id,
            triggered_by_email=actor_email,
        )
        db.add(build_row)
        await db.flush()
        build_id = build_row.id

    append_audit_log(
        db,
        workspace_id=workspace_id,
        action="connector.build_triggered",
        resource_type="ci_connection",
        resource_id=connector_id,
        actor_id=actor_id,
        actor_email=actor_email,
        metadata={
            "job_name": requested,
            "build_id": build_id,
            "http_status": result.http_status,
            "queued": result.status == "queued",
            "status": result.status,
        },
    )
    await db.commit()

    if result.status != "queued":
        detail = result.error or "Jenkins trigger failed"
        if result.status == "blocked":
            raise HTTPException(status_code=400, detail=detail)
        if result.http_status == 404:
            raise HTTPException(status_code=404, detail=detail)
        if result.http_status is None and result.status == "failed":
            # Local validation failures (job path, credential format) keep their 400 contract.
            raise HTTPException(status_code=400, detail=detail)
        raise HTTPException(status_code=502, detail=detail)

    return {
        "connector_id": row.id,
        "build_id": build_id,
        "status": "queued",
        "job_name": requested,
        "queue_url": result.queue_url,
        "http_status": result.http_status,
    }


async def mark_connector_synced(db: AsyncSession, workspace_id: str, connector_id: str) -> None:
    now = utcnow()
    stmt = (
        update(CIConnection)
        .where(CIConnection.id == connector_id, CIConnection.workspace_id == workspace_id)
        .values(last_sync_at=now, updated_at=now)
    )
    await db.execute(stmt)
    await db.commit()
