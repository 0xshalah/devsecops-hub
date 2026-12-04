#!/usr/bin/env python3
"""Small dependency-free load probe for the local API.

Usage:
  python scripts/load_test.py --email owner@devsecops.local --password '...' --iterations 50
  python scripts/load_test.py --base-url http://127.0.0.1:8000 --cookie-file cookies.txt

Prints p50/p95/p99 and status counts. It is intentionally not a benchmark harness; it is the
smallest repeatable check that a page is not timing out under a normal operator session.
"""

from __future__ import annotations

import argparse
import http.cookiejar
import json
import statistics
import time
import urllib.error
import urllib.request


def _request(opener: urllib.request.OpenerDirector, url: str) -> tuple[int, bytes]:
    try:
        with opener.open(url, timeout=15) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--email")
    parser.add_argument("--password")
    parser.add_argument("--cookie-file", help="Netscape cookie file exported from a browser")
    parser.add_argument("--iterations", type=int, default=30)
    parser.add_argument(
        "--paths",
        default="/api/v1/findings?page_size=50,/api/v1/services,/api/v1/metrics/overview",
    )
    args = parser.parse_args()

    jar = http.cookiejar.MozillaCookieJar()
    if args.cookie_file:
        jar.load(args.cookie_file, ignore_discard=True, ignore_expires=True)
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))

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
    durations: list[float] = []
    statuses: dict[int, int] = {}
    for _ in range(args.iterations):
        for path in paths:
            started = time.perf_counter()
            status, _payload = _request(opener, f"{args.base_url}{path}")
            durations.append((time.perf_counter() - started) * 1000)
            statuses[status] = statuses.get(status, 0) + 1

    durations.sort()

    def pct(p: float) -> float:
        index = min(len(durations) - 1, max(0, int(round((p / 100) * len(durations) + 0.5)) - 1))
        return round(durations[index], 2)

    print(
        json.dumps(
            {
                "requests": len(durations),
                "p50_ms": pct(50),
                "p95_ms": pct(95),
                "p99_ms": pct(99),
                "statuses": statuses,
                "budget_p95_ms": 500,
                "within_budget": pct(95) <= 500 and all(code < 500 for code in statuses),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
