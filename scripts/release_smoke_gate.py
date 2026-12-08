#!/usr/bin/env python3
"""Fail-closed release smoke test gate checking /health, /api/v1/health/ready, /api/v1/status, and /metrics (R2)."""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request


def _fetch(url: str, *, headers: dict[str, str] | None = None, timeout: float = 5.0) -> tuple[int, str]:
    req = urllib.request.Request(url, headers=headers or {}, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return int(resp.status), resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return int(exc.code), exc.read().decode("utf-8", "replace")
    except Exception as exc:
        return 0, f"{type(exc).__name__}: {exc}"


def run_smoke(base_url: str, *, frontend_url: str = "", metrics_token: str = "", timeout: float = 5.0) -> tuple[bool, str]:
    base = base_url.rstrip("/")
    checks = [
        ("/health", "health", None),
        ("/api/v1/health/ready", "ready", None),
        ("/api/v1/status", "status", None),
    ]
    for path, name, hdrs in checks:
        code, body = _fetch(f"{base}{path}", headers=hdrs, timeout=timeout)
        if code != 200:
            return False, f"smoke_failed endpoint={path} status={code} detail={body[:160]}"
        if name == "status":
            try:
                parsed = json.loads(body)
            except json.JSONDecodeError:
                return False, f"smoke_failed endpoint={path} invalid_json"
            if not parsed.get("service"):
                return False, f"smoke_failed endpoint={path} missing_service_field"

    m_headers = {"Authorization": f"Bearer {metrics_token}"} if metrics_token else {}
    m_code, m_body = _fetch(f"{base}/metrics", headers=m_headers, timeout=timeout)
    if m_code != 200:
        return False, f"smoke_failed endpoint=/metrics status={m_code}"
    if "db_up" not in m_body:
        return False, "smoke_failed endpoint=/metrics missing_db_up_metric"

    if frontend_url:
        fe = frontend_url.rstrip("/")
        fe_code, _ = _fetch(f"{fe}/status", timeout=timeout)
        if fe_code != 200:
            return False, f"smoke_failed frontend=/status status={fe_code}"

    extra = f" frontend={frontend_url}" if frontend_url else ""
    return True, f"smoke_ok base={base}{extra}"


def main() -> int:
    parser = argparse.ArgumentParser(description="Fail-closed release smoke gate")
    parser.add_argument("--base", default="http://127.0.0.1:8000", help="Backend base URL")
    parser.add_argument("--frontend", default="", help="Optional frontend base URL")
    parser.add_argument("--timeout", type=float, default=5.0, help="Per-check timeout seconds")
    args = parser.parse_args()

    ok, msg = run_smoke(
        args.base,
        frontend_url=args.frontend,
        metrics_token=os.environ.get("METRICS_TOKEN", "").strip(),
        timeout=args.timeout,
    )
    print(msg, file=sys.stdout if ok else sys.stderr)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
