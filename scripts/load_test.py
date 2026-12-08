#!/usr/bin/env python3
"""Deterministic dependency-free load harness for DevSecOps Hub.

Usage:
  python scripts/load_test.py --email owner@devsecops.local --password '...' --iterations 50
  python scripts/load_test.py --base-url http://127.0.0.1:8002 --bearer-token-env PERF_TOKEN \
    --workspace-id 11111111-1111-4111-8111-111111111111 --iterations 25 --budget-p95-ms 500 --fail-on-budget
"""

from __future__ import annotations

import argparse
import http.cookiejar
import json
import math
import os
import time
import urllib.error
import urllib.request


def compute_percentiles(durations_ms: list[float]) -> dict[str, float]:
    if not durations_ms:
        return {"p50_ms": 0.0, "p95_ms": 0.0, "p99_ms": 0.0}
    ordered = sorted(durations_ms)

    def pct(p: float) -> float:
        index = min(len(ordered) - 1, max(0, math.ceil((p / 100.0) * len(ordered)) - 1))
        return round(ordered[index], 2)

    return {"p50_ms": pct(50), "p95_ms": pct(95), "p99_ms": pct(99)}


def evaluate_report(stats: dict[str, float], statuses: dict[int, int], *, budget_p95_ms: float) -> bool:
    if not statuses:
        return False
    if any(code >= 500 or code < 200 for code in statuses):
        return False
    return float(stats.get("p95_ms", 0.0)) <= float(budget_p95_ms)


def _request(
    opener: urllib.request.OpenerDirector, url: str, headers: dict[str, str]
) -> tuple[int, bytes]:
    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with opener.open(req, timeout=30) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--email")
    parser.add_argument("--password")
    parser.add_argument("--cookie-file", help="Netscape cookie file exported from a browser")
    parser.add_argument("--bearer-token-env", help="Env var holding a Bearer JWT (never passed on argv)")
    parser.add_argument("--workspace-id", help="Optional X-Workspace-ID header value")
    parser.add_argument("--iterations", type=int, default=30)
    parser.add_argument("--budget-p95-ms", type=float, default=500.0)
    parser.add_argument("--fail-on-budget", action="store_true")
    parser.add_argument(
        "--paths",
        default="/api/v1/findings?page_size=50,/api/v1/services,/api/v1/metrics/overview",
    )
    args = parser.parse_args()

    jar = http.cookiejar.MozillaCookieJar()
    if args.cookie_file:
        jar.load(args.cookie_file, ignore_discard=True, ignore_expires=True)
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))

    headers: dict[str, str] = {}
    if args.bearer_token_env:
        token = os.environ.get(args.bearer_token_env, "").strip()
        if not token:
            raise SystemExit(f"Env var {args.bearer_token_env} is empty")
        headers["Authorization"] = f"Bearer {token}"
    if args.workspace_id:
        headers["X-Workspace-ID"] = args.workspace_id.strip()

    if args.email and args.password:
        body = json.dumps({"email": args.email, "password": args.password}).encode()
        request = urllib.request.Request(
            f"{args.base_url}/api/v1/auth/login",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with opener.open(request, timeout=15) as response:
            if response.status != 200:
                raise SystemExit(f"login failed: HTTP {response.status}")

    paths = [item.strip() for item in args.paths.split(",") if item.strip()]
    all_durations: list[float] = []
    all_statuses: dict[int, int] = {}
    per_path_durations: dict[str, list[float]] = {p: [] for p in paths}
    per_path_statuses: dict[str, dict[int, int]] = {p: {} for p in paths}

    for _ in range(args.iterations):
        for path in paths:
            started = time.perf_counter()
            status, _payload = _request(opener, f"{args.base_url}{path}", headers)
            dur_ms = (time.perf_counter() - started) * 1000.0
            all_durations.append(dur_ms)
            all_statuses[status] = all_statuses.get(status, 0) + 1
            per_path_durations[path].append(dur_ms)
            p_st = per_path_statuses[path]
            p_st[status] = p_st.get(status, 0) + 1

    overall = compute_percentiles(all_durations)
    by_path: dict[str, dict[str, object]] = {}
    all_paths_ok = True
    for path in paths:
        p_stats = compute_percentiles(per_path_durations[path])
        p_ok = evaluate_report(p_stats, per_path_statuses[path], budget_p95_ms=args.budget_p95_ms)
        all_paths_ok = all_paths_ok and p_ok
        by_path[path] = {
            "requests": len(per_path_durations[path]),
            **p_stats,
            "statuses": per_path_statuses[path],
            "within_budget": p_ok,
        }

    within_budget = evaluate_report(overall, all_statuses, budget_p95_ms=args.budget_p95_ms) and all_paths_ok
    report = {
        "requests": len(all_durations),
        **overall,
        "statuses": all_statuses,
        "budget_p95_ms": args.budget_p95_ms,
        "within_budget": within_budget,
        "by_path": by_path,
    }
    print(json.dumps(report, indent=2))
    if args.fail_on_budget and not within_budget:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
