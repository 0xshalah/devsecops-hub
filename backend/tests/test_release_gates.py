"""R2 tests: Fail-closed release migration gate and release smoke gate."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
import sys
import threading

ROOT_DIR = Path(__file__).resolve().parents[2]
MIG_GATE = ROOT_DIR / "scripts" / "release_migration_gate.py"
SMOKE_GATE = ROOT_DIR / "scripts" / "release_smoke_gate.py"


def test_release_migration_gate_passes_clean_repo_and_fails_on_broken_migration(tmp_path: Path):
    assert MIG_GATE.is_file(), "scripts/release_migration_gate.py is missing"

    clean = subprocess.run(
        [sys.executable, str(MIG_GATE)],
        cwd=str(ROOT_DIR),
        capture_output=True,
        text=True,
        check=False,
    )
    assert clean.returncode == 0, clean.stderr + clean.stdout
    assert "release_migration_gate_ok" in clean.stdout

    # Broken migration directory: valid checksum, missing rollback -> MUST fail non-zero
    bad_dir = tmp_path / "migs"
    bad_dir.mkdir()
    mig_file = bad_dir / "20261209000000_broken.sql"
    mig_file.write_text("CREATE TABLE broken_no_guard (id int);\n", encoding="utf-8")
    subprocess.run(
        [sys.executable, str(ROOT_DIR / "scripts" / "migration_checksums.py"), "--dir", str(bad_dir), "--update"],
        check=True,
    )
    failed = subprocess.run(
        [sys.executable, str(MIG_GATE), "--dir", str(bad_dir)],
        cwd=str(ROOT_DIR),
        capture_output=True,
        text=True,
        check=False,
    )
    assert failed.returncode != 0


def test_release_smoke_gate_passes_healthy_target_and_fails_degraded():
    assert SMOKE_GATE.is_file(), "scripts/release_smoke_gate.py is missing"
    state = {"ready_code": 200, "metrics_body": "db_up 1\n"}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:  # noqa: A002
            return

        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/health":
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"status": "ok"}).encode())
            elif self.path == "/api/v1/health/ready":
                self.send_response(state["ready_code"])
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"status": "ready" if state["ready_code"] == 200 else "down"}).encode())
            elif self.path == "/api/v1/status":
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"service": "devsecops-hub", "status": "ok"}).encode())
            elif self.path == "/metrics":
                self.send_response(200)
                self.send_header("Content-Type", "text/plain")
                self.end_headers()
                self.wfile.write(state["metrics_body"].encode())
            else:
                self.send_response(404)
                self.end_headers()

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{port}"
    try:
        ok = subprocess.run(
            [sys.executable, str(SMOKE_GATE), "--base", base_url],
            cwd=str(ROOT_DIR),
            capture_output=True,
            text=True,
            check=False,
        )
        assert ok.returncode == 0, ok.stderr + ok.stdout
        assert "smoke_ok" in ok.stdout

        state["ready_code"] = 503
        fail_ready = subprocess.run(
            [sys.executable, str(SMOKE_GATE), "--base", base_url],
            cwd=str(ROOT_DIR),
            capture_output=True,
            text=True,
            check=False,
        )
        assert fail_ready.returncode != 0

        state["ready_code"] = 200
        state["metrics_body"] = "other_metric 1\n"
        fail_metrics = subprocess.run(
            [sys.executable, str(SMOKE_GATE), "--base", base_url],
            cwd=str(ROOT_DIR),
            capture_output=True,
            text=True,
            check=False,
        )
        assert fail_metrics.returncode != 0
    finally:
        server.shutdown()
        server.server_close()
