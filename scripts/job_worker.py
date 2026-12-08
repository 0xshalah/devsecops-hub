#!/usr/bin/env python3
"""Standalone background job queue worker for DevSecOps Hub."""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.core.database import dispose_engine, get_session_factory  # noqa: E402
from app.services.job_queue_service import process_due_jobs, refresh_queue_metrics  # noqa: E402


async def run_once(limit: int) -> dict[str, object]:
    factory = get_session_factory()
    async with factory() as db:
        ran = await process_due_jobs(db, limit=limit)
        totals = await refresh_queue_metrics(db)
    return {
        "processed": len(ran),
        "succeeded": sum(1 for j in ran if j.status == "succeeded"),
        "dead_letter": sum(1 for j in ran if j.status == "dead_letter"),
        "queue_totals": totals,
    }


async def run_loop(limit: int, poll_seconds: float, once: bool) -> None:
    try:
        while True:
            summary = await run_once(limit)
            print(json.dumps(summary), flush=True)
            if once:
                return
            await asyncio.sleep(poll_seconds)
    finally:
        await dispose_engine()


def main() -> int:
    parser = argparse.ArgumentParser(description="DevSecOps Hub background job worker")
    parser.add_argument("--once", action="store_true", help="Process one batch of due jobs and exit")
    parser.add_argument("--limit", type=int, default=20, help="Max jobs per batch")
    parser.add_argument("--poll-seconds", type=float, default=5.0, help="Seconds between polls")
    args = parser.parse_args()
    asyncio.run(run_loop(args.limit, args.poll_seconds, args.once))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
