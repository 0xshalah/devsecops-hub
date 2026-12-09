#!/usr/bin/env python3
"""Self-hosted SSE fanout latency benchmark: N concurrent SSE subscribers x M events.

Usage:
  python scripts/realtime_load_test.py --clients 50 --events 100 --output docs/evidence/realtime/load-test.json
"""

from __future__ import annotations

import argparse
import asyncio
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import socket
import sys
import time
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, max(0, math.ceil((pct / 100.0) * len(sorted_vals)) - 1))
    return round(sorted_vals[idx], 2)


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


async def run_load_test(clients: int, events: int) -> dict[str, Any]:
    os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
    os.environ.setdefault("JWT_SECRET", "realtime-load-test-secret-key-at-least-32-bytes")
    os.environ.setdefault("COOKIE_SECURE", "false")

    import httpx
    import uvicorn
    from app.core.config import settings
    from app.core.database import get_engine, get_session_factory
    from app.main import app
    from app.models.domain import Base
    from app.services.realtime_hub import realtime_hub
    from app.services.realtime_service import emit_realtime_event

    settings.realtime_max_sse_per_workspace = max(settings.realtime_max_sse_per_workspace, clients + 10)
    settings.realtime_max_sse_per_user = max(settings.realtime_max_sse_per_user, clients + 10)
    settings.realtime_subscriber_queue_size = max(settings.realtime_subscriber_queue_size, events + 50)
    realtime_hub.reset_for_tests()

    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    factory = get_session_factory()
    port = _free_port()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error", access_log=False)
    server = uvicorn.Server(config)
    srv_task = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.05)

    async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}", timeout=15.0) as setup_client:
        setup_res = await setup_client.post(
            "/api/v1/auth/setup",
            json={
                "full_name": "Load Test Owner",
                "email": "loadtest@devsecops-hub.org",
                "password": "LoadTestPass!2026#Secure",
                "workspace_name": "Load Test WS",
                "mode": "team",
            },
        )
        assert setup_res.status_code == 201, f"Setup failed: {setup_res.status_code} {setup_res.text}"
        ws_id = setup_res.json()["active_workspace"]["id"]
        token = setup_res.cookies.get("dsh_access") or setup_client.cookies.get("dsh_access")
        assert token, "Missing dsh_access cookie"

    ready_count = 0
    all_ready = asyncio.Event()
    publish_ts: dict[str, float] = {}
    latencies_ms: list[float] = []
    dropped = 0
    received_counts: list[int] = [0] * clients

    async def subscriber_task(idx: int) -> None:
        nonlocal ready_count, dropped
        limits = httpx.Limits(max_connections=clients + 20, max_keepalive_connections=clients + 20)
        async with httpx.AsyncClient(
            base_url=f"http://127.0.0.1:{port}",
            cookies={"dsh_access": token},
            timeout=httpx.Timeout(30.0, read=30.0),
            limits=limits,
        ) as client:
            try:
                async with client.stream("GET", f"/api/v1/events/stream?max_events={events}") as resp:
                    if resp.status_code != 200:
                        dropped += 1
                        return
                    cur_event = ""
                    async for line in resp.aiter_lines():
                        if line.startswith("event:"):
                            cur_event = line.split(":", 1)[1].strip()
                        elif line.startswith("data:"):
                            raw = line.split(":", 1)[1].strip()
                            if cur_event == "ready":
                                ready_count += 1
                                if ready_count >= clients:
                                    all_ready.set()
                            elif cur_event == "scan_run.completed":
                                payload = json.loads(raw)
                                rid = str(payload.get("resource_id") or "")
                                t0 = publish_ts.get(rid)
                                if t0 is not None:
                                    latencies_ms.append((time.perf_counter() - t0) * 1000.0)
                                received_counts[idx] += 1
                                if received_counts[idx] >= events:
                                    break
            except Exception:
                dropped += 1

    try:
        tasks = [asyncio.create_task(subscriber_task(i)) for i in range(clients)]
        await asyncio.wait_for(all_ready.wait(), timeout=20.0)
        peak_active = realtime_hub.active_counts(ws_id)["workspace"]

        t_start = time.perf_counter()
        for seq_idx in range(events):
            rid = f"load-run-{seq_idx:04d}"
            async with factory() as db:
                await emit_realtime_event(
                    db,
                    workspace_id=ws_id,
                    event_type="scan_run.completed",
                    resource_type="scan_run",
                    resource_id=rid,
                    payload={"id": rid, "index": seq_idx, "status": "completed"},
                )
                publish_ts[rid] = time.perf_counter()
                await db.commit()
            if seq_idx % 10 == 9:
                await asyncio.sleep(0.01)

        await asyncio.wait_for(asyncio.gather(*tasks), timeout=30.0)
        total_wall_ms = round((time.perf_counter() - t_start) * 1000.0, 2)
        await asyncio.sleep(0.2)
        leaked_after = realtime_hub.active_counts(ws_id)["workspace"]
    finally:
        server.should_exit = True
        await srv_task

    latencies_ms.sort()
    expected_deliveries = clients * events
    actual_deliveries = sum(received_counts)
    result = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "clients": clients,
        "events": events,
        "expected_deliveries": expected_deliveries,
        "actual_deliveries": actual_deliveries,
        "dropped_connections": dropped,
        "peak_active_connections": peak_active,
        "leaked_connections_after_disconnect": leaked_after,
        "total_wall_ms": total_wall_ms,
        "latency_ms": {
            "min": round(latencies_ms[0], 2) if latencies_ms else 0.0,
            "p50": _percentile(latencies_ms, 50),
            "p95": _percentile(latencies_ms, 95),
            "p99": _percentile(latencies_ms, 99),
            "max": round(latencies_ms[-1], 2) if latencies_ms else 0.0,
        },
        "pass": (
            dropped == 0
            and actual_deliveries == expected_deliveries
            and leaked_after == 0
            and _percentile(latencies_ms, 95) <= 1000.0
            and _percentile(latencies_ms, 99) <= 2000.0
        ),
    }
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="DevSecOps Hub self-hosted SSE load test")
    parser.add_argument("--clients", type=int, default=50)
    parser.add_argument("--events", type=int, default=100)
    parser.add_argument("--output", type=str, default="")
    args = parser.parse_args()

    result = asyncio.run(run_load_test(args.clients, args.events))
    text = json.dumps(result, indent=2)
    print(text)
    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(text + "\n", encoding="utf-8")
    return 0 if result["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
