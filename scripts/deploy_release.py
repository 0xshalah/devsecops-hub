#!/usr/bin/env python3
"""Staging deploy / promote script with migration gate, smoke verification, and local release state tracking (R3)."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT_DIR = Path(__file__).resolve().parents[1]


def _default_git_sha() -> str:
    res = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(ROOT_DIR), capture_output=True, text=True, check=False)
    return res.stdout.strip() if res.returncode == 0 and res.stdout.strip() else "unknown00"


def _load_state(path: Path) -> dict:
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"active": {}, "history": []}


def main() -> int:
    parser = argparse.ArgumentParser(description="Deploy or promote a verified release and record audit state")
    parser.add_argument("--env", choices=["staging", "production"], required=True)
    parser.add_argument("--action", choices=["deploy", "promote"], default="deploy")
    parser.add_argument("--sha", default="", help="Git SHA to deploy (defaults to HEAD)")
    parser.add_argument("--target-url", default="http://127.0.0.1:8000", help="Target backend URL for smoke check")
    parser.add_argument("--state-file", default="artifacts/release/deploy-state.json")
    parser.add_argument("--actor", default="operator")
    args = parser.parse_args()

    started = time.monotonic()
    sha = (args.sha or _default_git_sha()).strip().lower()
    state_path = Path(args.state_file)
    if not state_path.is_absolute():
        state_path = ROOT_DIR / state_path
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state = _load_state(state_path)

    if args.action == "promote" and args.env == "production":
        staged_ok = any(
            h.get("environment") == "staging" and h.get("git_sha") == sha and h.get("smoke_passed") is True
            for h in state["history"]
        )
        if not staged_ok:
            print(f"promote_blocked sha={sha} reason=not_verified_on_staging", file=sys.stderr)
            return 1

    mig = subprocess.run(
        [sys.executable, str(ROOT_DIR / "scripts" / "release_migration_gate.py")],
        cwd=str(ROOT_DIR),
        capture_output=True,
        text=True,
        check=False,
    )
    if mig.returncode != 0:
        print(f"deploy_failed stage=migration_gate detail={(mig.stderr or mig.stdout).strip()}", file=sys.stderr)
        return 1

    smoke = subprocess.run(
        [sys.executable, str(ROOT_DIR / "scripts" / "release_smoke_gate.py"), "--base", args.target_url],
        cwd=str(ROOT_DIR),
        capture_output=True,
        text=True,
        check=False,
    )
    if smoke.returncode != 0:
        print(f"deploy_failed stage=smoke detail={(smoke.stderr or smoke.stdout).strip()}", file=sys.stderr)
        return 1

    duration = round(time.monotonic() - started, 3)
    record = {
        "environment": args.env,
        "action": args.action,
        "git_sha": sha,
        "actor": args.actor,
        "smoke_passed": True,
        "duration_seconds": duration,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    state["active"][args.env] = record
    state["history"].append(record)
    state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    print(f"deploy_ok env={args.env} action={args.action} sha={sha[:12]} duration_s={duration}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
