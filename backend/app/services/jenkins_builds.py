"""Jenkins Build API client: queue, build metadata, wfapi stages, progressive console, stop/cancel, artifacts."""

from collections.abc import AsyncIterator
from datetime import datetime, timezone
import mimetypes
import re
from typing import Any
from urllib.parse import quote, urljoin, urlparse

import httpx

from app.core.ssrf import SSRFBlockedError, safe_request, validate_connector_url
from app.models.domain import CIConnection
from app.services.connectors_service import (
    _fetch_jenkins_crumb,
    _private_http_allowed,
    build_jenkins_auth_headers,
)

_CONSOLE_NOTE_RE = re.compile(r"\x1b\[8mha:[^\x1b]*\x1b\[0m")
_QUEUE_ID_RE = re.compile(r"/queue/item/(\d+)")
_JENKINS_BUILD_PATH_RE = re.compile(r"^(/job/[A-Za-z0-9._~%+-]+)+/(\d+)/?$")
_REDACT_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?i)(Authorization\s*:\s*)(?:Bearer|Basic)\s+[A-Za-z0-9._~+/=-]+"), r"\1[REDACTED]"),
    (re.compile(r"(?i)\b(Bearer\s+)[A-Za-z0-9._~+/=-]{8,}"), r"\1[REDACTED]"),
    (re.compile(r"(?i)\b(Basic\s+)[A-Za-z0-9+/=]{8,}"), r"\1[REDACTED]"),
    (re.compile(r"(?i)\b(password|passwd|token|secret|api_key|apikey|access_key)(\s*[:=]\s*)([^\s\"'&;,]+)"), r"\1\2[REDACTED]"),
    (re.compile(r"\bdsh_(?:mcp|sa)_[A-Za-z0-9._-]{8,}"), "[REDACTED_TOKEN]"),
)
_STAGE_STATUS_MAP = {
    "IN_PROGRESS": "running",
    "PAUSED_PENDING_INPUT": "running",
    "SUCCESS": "success",
    "FAILED": "failure",
    "ABORTED": "aborted",
    "UNSTABLE": "unstable",
    "NOT_EXECUTED": "skipped",
}
_RESULT_MAP = {
    "SUCCESS": "success",
    "FAILURE": "failure",
    "ABORTED": "aborted",
    "UNSTABLE": "unstable",
    "NOT_BUILT": "aborted",
}


class ArtifactPathError(ValueError):
    pass


class ArtifactTooLargeError(ValueError):
    pass


def parse_queue_id(queue_url: str | None) -> str | None:
    if not queue_url:
        return None
    match = _QUEUE_ID_RE.search(queue_url)
    return match.group(1) if match else None


def validate_same_origin_url(base_url: str, candidate_url: str) -> str:
    """Resolve candidate_url against base_url and require identical scheme, host, and port."""
    raw = (candidate_url or "").strip()
    if not raw:
        raise SSRFBlockedError("Empty Jenkins URL")
    base = urlparse(base_url)
    resolved = urljoin(base_url.rstrip("/") + "/", raw)
    target = urlparse(resolved)
    if not base.hostname or not target.hostname:
        raise SSRFBlockedError("Invalid Jenkins URL origin")
    base_port = base.port or (443 if base.scheme == "https" else 80)
    target_port = target.port or (443 if target.scheme == "https" else 80)
    if (
        target.scheme.lower() != base.scheme.lower()
        or target.hostname.lower() != base.hostname.lower()
        or target_port != base_port
    ):
        raise SSRFBlockedError("Jenkins executable/queue URL left connector origin")
    return resolved


def rebase_jenkins_build_url(base_url: str, executable_url: str, build_number: int) -> str:
    """Rebase a Jenkins executable.url onto connector base_url after strictly validating its /job/.../<n>/ path.

    Jenkins populates executable.url from its public JCasC jenkinsLocationConfiguration.url
    (e.g. http://localhost:8080/job/ci/1/), which often differs from the backend's internal
    connector base_url (e.g. http://jenkins:8080 in Docker/K8s). We never connect to the host
    inside executable.url; we validate the Jenkins build path strictly and bind it to base_url.
    """
    raw = (executable_url or "").strip()
    if not raw or "\\" in raw or "%2e" in raw.lower():
        raise SSRFBlockedError("Invalid Jenkins executable URL")
    parsed = urlparse(urljoin(base_url.rstrip("/") + "/", raw))
    if parsed.query or parsed.fragment:
        raise SSRFBlockedError("Unexpected query or fragment in Jenkins executable URL")
    match = _JENKINS_BUILD_PATH_RE.fullmatch(parsed.path or "")
    if not match or ".." in parsed.path or int(match.group(2)) != int(build_number):
        raise SSRFBlockedError("Jenkins executable URL path failed strict build validation")
    normalized_path = parsed.path if parsed.path.endswith("/") else f"{parsed.path}/"
    return validate_same_origin_url(base_url, f"{base_url.rstrip('/')}{normalized_path}")


def redact_console_text(text: str, extra_secrets: list[str] | None = None) -> str:
    """Strip Jenkins console-note binary markers and redact credentials before persist or stream."""
    if not text:
        return ""
    cleaned = _CONSOLE_NOTE_RE.sub("", text)
    for pattern, repl in _REDACT_PATTERNS:
        cleaned = pattern.sub(repl, cleaned)
    for secret in extra_secrets or ():
        val = (secret or "").strip()
        if len(val) >= 6:
            cleaned = cleaned.replace(val, "[REDACTED]")
    return cleaned


def sanitize_artifact_relative_path(relative_path: str) -> str:
    """Reject traversal, absolute paths, backslashes, and control characters."""
    raw = (relative_path or "").strip()
    if not raw or raw.startswith("/") or "\\" in raw or any(ord(c) < 32 or ord(c) == 127 for c in raw):
        raise ArtifactPathError("Invalid artifact path")
    segments = [seg for seg in raw.split("/") if seg]
    if not segments or any(seg in {".", ".."} or ".." in seg for seg in segments):
        raise ArtifactPathError("Artifact path traversal rejected")
    return "/".join(segments)


def sanitize_download_filename(file_name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", (file_name or "artifact").strip()).strip("._")
    return (cleaned or "artifact")[:128]


def _normalize_stage_status(raw: str | None) -> str:
    return _STAGE_STATUS_MAP.get(str(raw or "").upper(), "pending")


def normalize_wfapi_stages(wf_payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Flatten Jenkins wfapi/describe stages (including nested parallel nodes) while preserving hierarchy."""
    stages_raw = wf_payload.get("stages")
    if not isinstance(stages_raw, list):
        return []
    out: list[dict[str, Any]] = []
    order = 0
    for stage in stages_raw:
        if not isinstance(stage, dict):
            continue
        order += 1
        err = stage.get("error") if isinstance(stage.get("error"), dict) else None
        stage_name = str(stage.get("name") or f"Stage {order}")
        out.append(
            {
                "id": str(stage.get("id") or order),
                "order": order,
                "name": stage_name,
                "parent_name": None,
                "status": _normalize_stage_status(stage.get("status")),
                "start_time_ms": stage.get("startTimeMillis"),
                "duration_ms": stage.get("durationMillis"),
                "pause_duration_ms": stage.get("pauseDurationMillis") or 0,
                "error_message": str(err.get("message"))[:300] if err and err.get("message") else None,
            }
        )
        nested = stage.get("stageFlowNodes") or stage.get("children") or []
        if isinstance(nested, list):
            for child in nested:
                if not isinstance(child, dict) or not child.get("name"):
                    continue
                order += 1
                c_err = child.get("error") if isinstance(child.get("error"), dict) else None
                out.append(
                    {
                        "id": str(child.get("id") or order),
                        "order": order,
                        "name": str(child.get("name")),
                        "parent_name": stage_name,
                        "status": _normalize_stage_status(child.get("status")),
                        "start_time_ms": child.get("startTimeMillis"),
                        "duration_ms": child.get("durationMillis"),
                        "pause_duration_ms": child.get("pauseDurationMillis") or 0,
                        "error_message": str(c_err.get("message"))[:300] if c_err and c_err.get("message") else None,
                    }
                )
    return out


def extract_git_metadata(build_payload: dict[str, Any]) -> tuple[str | None, str | None]:
    actions = build_payload.get("actions")
    if not isinstance(actions, list):
        return None, None
    for act in actions:
        if not isinstance(act, dict):
            continue
        rev = act.get("lastBuiltRevision")
        if isinstance(rev, dict):
            sha = str(rev.get("SHA1") or "").strip()[:40] or None
            branches = rev.get("branch")
            branch_name: str | None = None
            if isinstance(branches, list) and branches and isinstance(branches[0], dict):
                raw_br = str(branches[0].get("name") or "").strip()
                branch_name = raw_br.replace("refs/remotes/origin/", "").replace("origin/", "")[:120] or None
            if sha or branch_name:
                return branch_name, sha
    return None, None


def _ms_to_dt(ms: Any) -> datetime | None:
    if not isinstance(ms, (int, float)) or ms <= 0:
        return None
    return datetime.fromtimestamp(ms / 1000.0, tz=timezone.utc)


def _normalize_build_status(building: bool, result: str | None) -> tuple[str, str | None]:
    if building:
        return "running", None
    norm_res = _RESULT_MAP.get(str(result or "").upper())
    if norm_res:
        return norm_res, norm_res
    return "unknown", None


async def resolve_queue_item(
    connector: CIConnection,
    queue_url: str,
    *,
    allowlist: list[str],
    timeout: float = 10.0,
) -> dict[str, Any]:
    validated = validate_same_origin_url(connector.base_url, queue_url).rstrip("/")
    api_url = f"{validated}/api/json?tree=id,blocked,buildable,cancelled,why,inQueueSince,executable[number,url]"
    allow_http = _private_http_allowed(api_url, allowlist)
    resp = await safe_request(
        "GET",
        api_url,
        allow_private_hosts=allowlist,
        allow_http=allow_http,
        headers=build_jenkins_auth_headers(connector) or None,
        timeout=timeout,
    )
    if resp.status_code == 404:
        return {"state": "missing", "reason": "Queue item no longer exists on Jenkins"}
    if resp.status_code >= 400:
        raise RuntimeError(f"Jenkins queue API returned HTTP {resp.status_code}")

    data = resp.json()
    if data.get("cancelled"):
        return {"state": "cancelled", "reason": str(data.get("why") or "Cancelled in Jenkins queue")[:300]}

    exe = data.get("executable")
    if isinstance(exe, dict) and exe.get("number") and exe.get("url"):
        build_number = int(exe["number"])
        build_url = rebase_jenkins_build_url(connector.base_url, str(exe["url"]), build_number)
        q_since = _ms_to_dt(data.get("inQueueSince"))
        queue_ms = int((datetime.now(timezone.utc) - q_since).total_seconds() * 1000) if q_since else None
        return {
            "state": "started",
            "build_number": build_number,
            "build_url": build_url,
            "queue_duration_ms": max(0, queue_ms) if queue_ms is not None else None,
            "reason": None,
        }

    why = str(data.get("why") or "Waiting for Jenkins executor")[:300]
    return {"state": "queued", "reason": why}


async def fetch_build(
    connector: CIConnection,
    build_url: str,
    *,
    allowlist: list[str],
    timeout: float = 10.0,
) -> dict[str, Any]:
    validated = validate_same_origin_url(connector.base_url, build_url).rstrip("/")
    tree = (
        "number,result,building,duration,estimatedDuration,timestamp,"
        "artifacts[fileName,relativePath],actions[lastBuiltRevision[SHA1,branch[name]]]"
    )
    api_url = f"{validated}/api/json?tree={tree}"
    allow_http = _private_http_allowed(api_url, allowlist)
    resp = await safe_request(
        "GET",
        api_url,
        allow_private_hosts=allowlist,
        allow_http=allow_http,
        headers=build_jenkins_auth_headers(connector) or None,
        timeout=timeout,
    )
    if resp.status_code == 404:
        return {"missing": True}
    if resp.status_code >= 400:
        raise RuntimeError(f"Jenkins build API returned HTTP {resp.status_code}")

    data = resp.json()
    building = bool(data.get("building"))
    status, norm_result = _normalize_build_status(building, data.get("result"))
    branch, commit_sha = extract_git_metadata(data)
    artifacts: list[dict[str, Any]] = []
    for item in data.get("artifacts") or []:
        if not isinstance(item, dict):
            continue
        rel = str(item.get("relativePath") or "").strip()
        fname = str(item.get("fileName") or "").strip()
        if not rel or not fname:
            continue
        try:
            clean_rel = sanitize_artifact_relative_path(rel)
        except ArtifactPathError:
            continue
        ctype, _ = mimetypes.guess_type(fname)
        artifacts.append(
            {
                "file_name": fname[:255],
                "relative_path": clean_rel,
                "size_bytes": item.get("size") if isinstance(item.get("size"), int) else None,
                "content_type": ctype or "application/octet-stream",
            }
        )

    duration = int(data["duration"]) if isinstance(data.get("duration"), (int, float)) and data["duration"] > 0 else None
    est = (
        int(data["estimatedDuration"])
        if isinstance(data.get("estimatedDuration"), (int, float)) and data["estimatedDuration"] > 0
        else None
    )
    return {
        "missing": False,
        "build_number": int(data["number"]) if data.get("number") is not None else None,
        "building": building,
        "status": status,
        "result": norm_result,
        "duration_ms": duration,
        "estimated_duration_ms": est,
        "started_at": _ms_to_dt(data.get("timestamp")),
        "branch": branch,
        "commit_sha": commit_sha,
        "artifacts": artifacts,
    }


async def fetch_stages(
    connector: CIConnection,
    build_url: str,
    *,
    allowlist: list[str],
    timeout: float = 10.0,
) -> tuple[bool, list[dict[str, Any]]]:
    validated = validate_same_origin_url(connector.base_url, build_url).rstrip("/")
    wf_url = f"{validated}/wfapi/describe"
    allow_http = _private_http_allowed(wf_url, allowlist)
    resp = await safe_request(
        "GET",
        wf_url,
        allow_private_hosts=allowlist,
        allow_http=allow_http,
        headers=build_jenkins_auth_headers(connector) or None,
        timeout=timeout,
    )
    if resp.status_code in {404, 405, 501}:
        return False, []
    if resp.status_code >= 400:
        return False, []
    payload = resp.json()
    if not isinstance(payload, dict):
        return False, []
    return True, normalize_wfapi_stages(payload)


async def fetch_console(
    connector: CIConnection,
    build_url: str,
    start_offset: int,
    *,
    allowlist: list[str],
    timeout: float = 10.0,
) -> dict[str, Any]:
    validated = validate_same_origin_url(connector.base_url, build_url).rstrip("/")
    safe_start = max(0, int(start_offset))
    url = f"{validated}/logText/progressiveText?start={safe_start}"
    allow_http = _private_http_allowed(url, allowlist)
    resp = await safe_request(
        "GET",
        url,
        allow_private_hosts=allowlist,
        allow_http=allow_http,
        headers=build_jenkins_auth_headers(connector) or None,
        timeout=timeout,
    )
    if resp.status_code == 404:
        return {"text": "", "next_offset": safe_start, "has_more": False}
    if resp.status_code >= 400:
        raise RuntimeError(f"Jenkins console API returned HTTP {resp.status_code}")

    raw_size = resp.headers.get("X-Text-Size") or resp.headers.get("x-text-size")
    try:
        next_offset = int(raw_size) if raw_size is not None else safe_start + len(resp.content)
    except ValueError:
        next_offset = safe_start + len(resp.content)
    more_hdr = (resp.headers.get("X-More-Data") or resp.headers.get("x-more-data") or "").strip().lower()
    return {
        "text": resp.text,
        "next_offset": max(safe_start, next_offset),
        "has_more": more_hdr == "true",
    }


async def stop_build(
    connector: CIConnection,
    build_url: str,
    *,
    allowlist: list[str],
    timeout: float = 15.0,
) -> int:
    validated = validate_same_origin_url(connector.base_url, build_url).rstrip("/")
    stop_url = f"{validated}/stop"
    allow_http = _private_http_allowed(stop_url, allowlist)
    auth_headers = build_jenkins_auth_headers(connector)
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
        crumb = await _fetch_jenkins_crumb(
            connector.base_url.rstrip("/"),
            allowlist=allowlist,
            allow_http=allow_http,
            headers=auth_headers,
            timeout_seconds=timeout,
            client=client,
        )
        req_headers = {**auth_headers, **({crumb[0]: crumb[1]} if crumb else {})}
        resp = await safe_request(
            "POST",
            stop_url,
            allow_private_hosts=allowlist,
            allow_http=allow_http,
            allow_3xx_response=True,
            headers=req_headers,
            timeout=timeout,
            client=client,
        )
        return resp.status_code


async def cancel_queue_item(
    connector: CIConnection,
    queue_id: str,
    *,
    allowlist: list[str],
    timeout: float = 15.0,
) -> int:
    clean_qid = re.sub(r"[^0-9]", "", str(queue_id or ""))
    if not clean_qid:
        raise ValueError("Invalid Jenkins queue ID")
    base = connector.base_url.rstrip("/")
    cancel_url = f"{base}/queue/cancelItem?id={clean_qid}"
    allow_http = _private_http_allowed(cancel_url, allowlist)
    auth_headers = build_jenkins_auth_headers(connector)
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
        crumb = await _fetch_jenkins_crumb(
            base,
            allowlist=allowlist,
            allow_http=allow_http,
            headers=auth_headers,
            timeout_seconds=timeout,
            client=client,
        )
        req_headers = {**auth_headers, **({crumb[0]: crumb[1]} if crumb else {})}
        resp = await safe_request(
            "POST",
            cancel_url,
            allow_private_hosts=allowlist,
            allow_http=allow_http,
            allow_3xx_response=True,
            headers=req_headers,
            timeout=timeout,
            client=client,
        )
        return resp.status_code


async def stream_artifact_bytes(
    connector: CIConnection,
    build_url: str,
    relative_path: str,
    *,
    allowlist: list[str],
    max_bytes: int,
    timeout: float = 30.0,
) -> AsyncIterator[bytes]:
    clean_rel = sanitize_artifact_relative_path(relative_path)
    validated = validate_same_origin_url(connector.base_url, build_url).rstrip("/")
    encoded_rel = "/".join(quote(seg, safe="") for seg in clean_rel.split("/"))
    artifact_url = f"{validated}/artifact/{encoded_rel}"
    allow_http = _private_http_allowed(artifact_url, allowlist)
    target = validate_connector_url(artifact_url, allow_private_hosts=allowlist, allow_http=allow_http)
    headers = {**build_jenkins_auth_headers(connector), "Host": target.host_header}
    extensions = {"sni_hostname": target.hostname} if target.scheme == "https" else {}

    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
        async with client.stream(
            "GET", target.pinned_url, headers=headers, extensions=extensions
        ) as resp:
            if 300 <= resp.status_code < 400:
                raise SSRFBlockedError(f"Artifact redirect blocked (HTTP {resp.status_code})")
            if resp.status_code == 404:
                raise FileNotFoundError("Artifact not found on Jenkins")
            if resp.status_code >= 400:
                raise RuntimeError(f"Jenkins artifact fetch failed (HTTP {resp.status_code})")
            cl_hdr = resp.headers.get("content-length")
            if cl_hdr and cl_hdr.isdigit() and int(cl_hdr) > max_bytes:
                raise ArtifactTooLargeError("Artifact exceeds maximum allowed download size")
            total = 0
            async for chunk in resp.aiter_bytes(chunk_size=65536):
                total += len(chunk)
                if total > max_bytes:
                    raise ArtifactTooLargeError("Artifact exceeds maximum allowed download size")
                yield chunk
