from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.metrics import reset_metrics
from app.main import app

client = TestClient(app)


def test_backup_status_ok_file_exposes_gauges(tmp_path: Path):
    reset_metrics()
    status_file = tmp_path / "backup_status.env"
    status_file.write_text(
        "status=ok\n"
        "finished_at=1796660000\n"
        "last_success_at=1796660000\n"
        "size_bytes=142336\n"
        "sha256=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\n"
        "file=devsecops-20261208T000000Z.dump.enc\n",
        encoding="utf-8",
    )
    previous = settings.backup_status_file
    settings.backup_status_file = str(status_file)
    try:
        resp = client.get("/metrics")
        assert resp.status_code == 200
        body = resp.text
        assert "backup_status_file_valid 1.0" in body
        assert "backup_last_status 1.0" in body
        assert "backup_last_success_timestamp_seconds 1796660000.0" in body
        assert "backup_last_size_bytes 142336.0" in body
    finally:
        settings.backup_status_file = previous


def test_backup_status_failed_file_preserves_last_success(tmp_path: Path):
    reset_metrics()
    status_file = tmp_path / "backup_status.env"
    status_file.write_text(
        "status=failed\n"
        "finished_at=1796663600\n"
        "last_success_at=1796660000\n"
        "size_bytes=0\n"
        "sha256=\n"
        "file=\n",
        encoding="utf-8",
    )
    previous = settings.backup_status_file
    settings.backup_status_file = str(status_file)
    try:
        body = client.get("/metrics").text
        assert "backup_status_file_valid 1.0" in body
        assert "backup_last_status 0.0" in body
        assert "backup_last_success_timestamp_seconds 1796660000.0" in body
        assert "backup_last_size_bytes 0.0" in body
    finally:
        settings.backup_status_file = previous


def test_backup_status_missing_and_malformed_mark_invalid(tmp_path: Path):
    reset_metrics()
    previous = settings.backup_status_file
    missing = tmp_path / "does_not_exist.env"
    settings.backup_status_file = str(missing)
    try:
        body = client.get("/metrics").text
        assert "backup_status_file_valid 0.0" in body
        assert "backup_last_status 0.0" in body
    finally:
        settings.backup_status_file = previous

    reset_metrics()
    malformed = tmp_path / "bad_status.env"
    malformed.write_text("status=unknown\nlast_success_at=not-a-number\n", encoding="utf-8")
    settings.backup_status_file = str(malformed)
    try:
        body = client.get("/metrics").text
        assert "backup_status_file_valid 0.0" in body
        assert "backup_last_status 0.0" in body
    finally:
        settings.backup_status_file = previous
