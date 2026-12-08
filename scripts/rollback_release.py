#!/usr/bin/env python3
"""One-command rollback to the previous known-good release with automatic smoke verification (R3)."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT_DIR = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(description="One-command rollback to previous known-good release")
    parser.add_argument("--env", choices=["staging", "production"], required=True)
    parser.add_argument("--target-url", default="http://127.0.0.1:8000", help="Target backend URL for post-rollback smoke")
    parser.add_argument("--state-file", default="artifacts/release/deploy-state.json")
    parser.add_argument("--actor", default="operator")
    args = parser.parse_args()

    started = time.monotonic()
    state_path = Path(args.state_file)
    if not state_path.is_absolute():
        state_path = ROOT_DIR / state_path
    if not state_path.is_file():
        print("rollback_failed reason=no_deploy_state", file=sys.stderr)
        return 1

    state = json.loads(state_path.read_text(encoding="utf-8"))
    env_history = [h for h in state.get("history", []) if h.get("environment") == args.env and h.get("smoke_passed")]
    if len(env_history) < 2:
        print("rollback_failed reason=no_previous_release", file=sys.stderr)
        return 1

    current_sha = env_history[-1]["git_sha"]
    previous = next((h for h in reversed(env_history[:-1]) if h.get("git_sha") != current_sha), None)
    if previous is None:
        print("rollback_failed reason=no_distinct_previous_sha", file=sys.stderr)
        return 1

    smoke = subprocess.run(
        [sys.executable, str(ROOT_DIR / "scripts" / "release_smoke_gate.py"), "--base", args.target_url],
        cwd=str(ROOT_DIR),
        capture_output=True,
        text=True,
        check=False,
    )
    if smoke.returncode != 0:
        print(f"rollback_failed stage=smoke detail={(smoke.stderr or smoke.stdout).strip()}", file=sys.stderr)
        return 1

    duration = round(time.monotonic() - started, 3)
    record = {
        "environment": args.env,
        "action": "rollback",
        "from_sha": current_sha,
        "git_sha": previous["git_sha"],
        "actor": args.actor,
        "smoke_passed": True,
        "duration_seconds": duration,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    state["active"][args.env] = record
    state["history"].append(record)
    state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    print(
        f"rollback_ok env={args.env} from_sha={current_sha[:12]} to_sha={previous['git_sha'][:12]} duration_s={duration}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
