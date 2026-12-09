import asyncio
import gzip
import hashlib
import json
import os
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from app.core.config import settings
from app.main import app
import app.services.storage_service as storage_mod
from app.services.storage_service import (
    InsforgeStorageAdapter,
    LocalFilesystemStorageAdapter,
    S3StorageAdapter,
    StorageError,
    get_storage_adapter,
    set_storage_adapter_override,
    validate_storage_object_key,
    validate_storage_provider,
)

client = TestClient(app)


def _sample_sarif(cve: str = "CVE-2026-49001") -> dict[str, Any]:
    return {
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "trivy",
                        "rules": [{"id": cve, "properties": {"security-severity": "8.8"}}],
                    }
                },
                "results": [
                    {
                        "ruleId": cve,
                        "message": {"text": "Vendor storage round-trip verification"},
                        "locations": [
                            {
                                "physicalLocation": {
                                    "artifactLocation": {"uri": "Dockerfile"},
                                    "region": {"startLine": 12},
                                }
                            }
                        ],
                    }
                ],
            }
        ],
    }


def test_validate_storage_provider_rejects_unknown_at_startup() -> None:
    assert validate_storage_provider("auto") == "auto"
    assert validate_storage_provider("LOCAL") == "local"
    assert validate_storage_provider(" s3 ") == "s3"
    assert validate_storage_provider("insforge") == "insforge"
    with pytest.raises(ValueError, match="Unsupported STORAGE_PROVIDER"):
        validate_storage_provider("gcs-unknown")


def test_provider_factory_auto_does_not_eagerly_construct_insforge(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    set_storage_adapter_override(None)

    def _forbid_insforge(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("InsforgeStorageAdapter must not be constructed when local/s3 is selected")

    monkeypatch.setattr(storage_mod, "InsforgeStorageAdapter", _forbid_insforge)
    monkeypatch.setattr(settings, "storage_local_path", str(tmp_path))
    monkeypatch.setattr(settings, "storage_provider", "auto")
    adapter_auto = get_storage_adapter()
    assert isinstance(adapter_auto, LocalFilesystemStorageAdapter)

    monkeypatch.setattr(settings, "storage_provider", "local")
    assert isinstance(get_storage_adapter(), LocalFilesystemStorageAdapter)

    monkeypatch.setattr(settings, "storage_provider", "s3")
    assert isinstance(get_storage_adapter(), S3StorageAdapter)


def test_provider_factory_insforge_and_backward_compat_auto(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    set_storage_adapter_override(None)
    monkeypatch.setattr(settings, "storage_local_path", "")
    monkeypatch.setattr(settings, "local_storage_dir", "")
    monkeypatch.setattr(settings, "storage_provider", "auto")
    assert isinstance(get_storage_adapter(), InsforgeStorageAdapter)

    monkeypatch.setattr(settings, "storage_provider", "insforge")
    assert isinstance(get_storage_adapter(), InsforgeStorageAdapter)


@pytest.mark.parametrize(
    "bad_key",
    [
        "",
        "/etc/passwd",
        "../escape.sarif.gz",
        "ws/../escape.sarif.gz",
        "ws/..hidden/file.gz",
        "ws/%2e%2e/escape.gz",
        "ws/%2E%2E/escape.gz",
        "ws/%2f/escape.gz",
        "ws/%5c/escape.gz",
        "ws\\backslash\\file.gz",
        "ws/control\x00char.gz",
        "ws/control\nchar.gz",
    ],
)
def test_key_validation_and_local_traversal_guards(bad_key: str, tmp_path: Path) -> None:
    with pytest.raises(StorageError):
        validate_storage_object_key(bad_key)

    adapter = LocalFilesystemStorageAdapter(root_dir=str(tmp_path))
    with pytest.raises(StorageError):
        asyncio.run(adapter.upload_bytes(bucket="sarif-archives", key=bad_key, data=b"test"))


def test_local_adapter_atomic_write_leaves_no_partial_or_tmp_on_crash(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    adapter = LocalFilesystemStorageAdapter(root_dir=str(tmp_path))

    def _crash_replace(_src: Any, _dst: Any) -> None:
        raise OSError("Simulated crash during atomic rename")

    monkeypatch.setattr(os, "replace", _crash_replace)
    with pytest.raises(StorageError, match="Local storage write failed"):
        asyncio.run(
            adapter.upload_bytes(
                bucket="sarif-archives",
                key="ws-1/svc-1/run-1/trivy.sarif.gz",
                data=b"payload-never-partial",
            )
        )

    leftover_files = [p for p in tmp_path.rglob("*") if p.is_file()]
    assert leftover_files == []


def test_local_adapter_sha256_integrity_restart_persistence_and_delete(tmp_path: Path) -> None:
    key = "ws-local/svc-api/run-42/trivy.sarif.gz"
    payload = gzip.compress(b'{"version":"2.1.0","runs":[]}')

    first = LocalFilesystemStorageAdapter(root_dir=str(tmp_path), bucket="sarif-archives")
    health = asyncio.run(first.health())
    assert health == {"provider": "local", "ok": True, "bucket": "sarif-archives"}
    asyncio.run(first.upload_bytes(bucket="sarif-archives", key=key, data=payload))

    # Re-instantiate on the same directory to verify restart / volume persistence
    restarted = LocalFilesystemStorageAdapter(root_dir=str(tmp_path), bucket="sarif-archives")
    fetched = asyncio.run(restarted.download_bytes(bucket="sarif-archives", key=key))
    assert fetched == payload

    # Tamper with stored bytes and confirm read-time SHA-256 verification rejects corruption
    stored_file = tmp_path / "sarif-archives" / "ws-local" / "svc-api" / "run-42" / "trivy.sarif.gz"
    assert stored_file.is_file()
    stored_file.write_bytes(b"corrupted-gzip-bytes")
    with pytest.raises(StorageError, match="SHA-256 mismatch"):
        asyncio.run(restarted.download_bytes(bucket="sarif-archives", key=key))

    # Delete removes both object and sidecar; subsequent read raises 404 StorageError
    asyncio.run(restarted.delete_object(bucket="sarif-archives", key=key))
    assert not stored_file.exists()
    assert not stored_file.with_name(f"{stored_file.name}.sha256").exists()
    with pytest.raises(StorageError, match="not found"):
        asyncio.run(restarted.download_bytes(bucket="sarif-archives", key=key))


def test_local_storage_full_api_ingest_download_and_missing_404(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, owner_cookies: dict[str, str]
) -> None:
    set_storage_adapter_override(None)
    monkeypatch.setattr(settings, "storage_provider", "local")
    monkeypatch.setattr(settings, "storage_local_path", str(tmp_path))

    res = client.post(
        "/api/v1/ingest/sarif",
        json={
            "service_id": "local-vendor-svc",
            "exposure": "internal",
            "external_run_id": f"local-run-{uuid4().hex[:8]}",
            "git_sha": "111122223333",
            "scanner_name": "trivy",
            "sarif": _sample_sarif(),
        },
        cookies=owner_cookies,
    )
    assert res.status_code == 200
    body = res.json()
    assert body["sarif_archive_status"] == "archived"
    run_id = body["scan_run_id"]

    dl = client.get(f"/api/v1/scan-runs/{run_id}/sarif", cookies=owner_cookies)
    assert dl.status_code == 200
    assert hashlib.sha256(dl.content).hexdigest() == body["sarif_sha256"]
    assert json.loads(gzip.decompress(dl.content).decode("utf-8"))["version"] == "2.1.0"

    # Remove underlying local object and confirm governance download maps StorageError -> 404
    for gz_path in tmp_path.rglob("*.sarif.gz"):
        gz_path.unlink()
    missing = client.get(f"/api/v1/scan-runs/{run_id}/sarif", cookies=owner_cookies)
    assert missing.status_code == 404


def test_s3_adapter_sanitizes_errors_and_maps_not_found() -> None:
    secret_ak = "test-s3-access-id-redacted"
    secret_sk = "test-s3-secret-val-redacted"
    adapter = S3StorageAdapter(
        endpoint_url="http://127.0.0.1:9000",
        region="us-east-1",
        bucket="sarif-archives",
        access_key_id=secret_ak,
        secret_access_key=secret_sk,
        use_path_style=True,
    )

    class _FakeClientError(Exception):
        def __init__(self, code: str, status: int, msg: str) -> None:
            super().__init__(msg)
            self.response = {
                "Error": {"Code": code, "Message": msg},
                "ResponseMetadata": {"HTTPStatusCode": status},
            }

    class _FakeBotoClient:
        def head_object(self, *, Bucket: str, Key: str) -> dict[str, Any]:
            _ = Bucket
            if "missing" in Key:
                raise _FakeClientError("404", 404, f"Not found using {secret_ak} / {secret_sk}")
            return {}

        def put_object(self, **_kwargs: Any) -> None:
            raise _FakeClientError("AccessDenied", 403, f"Denied for {secret_ak} {secret_sk}")

    adapter._client = _FakeBotoClient()
    assert asyncio.run(adapter.head_object(bucket="sarif-archives", key="ws/svc/run/missing.gz")) is False

    with pytest.raises(StorageError, match="not found") as nf_exc:
        asyncio.run(adapter.download_bytes(bucket="sarif-archives", key="ws/svc/run/missing.gz"))
    assert secret_ak not in str(nf_exc.value)
    assert secret_sk not in str(nf_exc.value)

    with pytest.raises(StorageError, match="S3 storage upload failed") as up_exc:
        asyncio.run(adapter.upload_bytes(bucket="sarif-archives", key="ws/svc/run/a.gz", data=b"x"))
    assert secret_ak not in str(up_exc.value)
    assert secret_sk not in str(up_exc.value)


def test_s3_minio_live_roundtrip_when_configured(
    monkeypatch: pytest.MonkeyPatch, owner_cookies: dict[str, str]
) -> None:
    endpoint = os.getenv("TEST_MINIO_ENDPOINT", "").strip()
    if not endpoint:
        pytest.skip("TEST_MINIO_ENDPOINT not set; skipped outside live MinIO verification")

    import boto3
    from botocore.config import Config

    access_key = os.getenv("TEST_MINIO_ACCESS_KEY", "minioadmin")
    secret_key = os.getenv("TEST_MINIO_SECRET_KEY", "minioadmin123")
    bucket = os.getenv("TEST_MINIO_BUCKET", "sarif-archives")

    raw_s3 = boto3.client(
        "s3",
        endpoint_url=endpoint,
        region_name="us-east-1",
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )
    existing = [b["Name"] for b in raw_s3.list_buckets().get("Buckets", [])]
    if bucket not in existing:
        raw_s3.create_bucket(Bucket=bucket)

    set_storage_adapter_override(None)
    monkeypatch.setattr(settings, "storage_provider", "s3")
    monkeypatch.setattr(settings, "s3_endpoint_url", endpoint)
    monkeypatch.setattr(settings, "s3_region", "us-east-1")
    monkeypatch.setattr(settings, "s3_bucket", bucket)
    monkeypatch.setattr(settings, "s3_access_key_id", access_key)
    monkeypatch.setattr(settings, "s3_secret_access_key", secret_key)
    monkeypatch.setattr(settings, "s3_use_path_style", True)

    adapter = get_storage_adapter()
    assert isinstance(adapter, S3StorageAdapter)
    assert asyncio.run(adapter.health()) == {"provider": "s3", "ok": True, "bucket": bucket}

    res = client.post(
        "/api/v1/ingest/sarif",
        json={
            "service_id": "s3-minio-svc",
            "exposure": "internet_facing_prod",
            "external_run_id": f"s3-run-{uuid4().hex[:8]}",
            "git_sha": "deadbeefcafe",
            "scanner_name": "trivy",
            "sarif": _sample_sarif("CVE-2026-49002"),
        },
        cookies=owner_cookies,
    )
    assert res.status_code == 200
    body = res.json()
    assert body["sarif_archive_status"] == "archived"
    run_id = body["scan_run_id"]

    dl = client.get(f"/api/v1/scan-runs/{run_id}/sarif", cookies=owner_cookies)
    assert dl.status_code == 200
    assert hashlib.sha256(dl.content).hexdigest() == body["sarif_sha256"]

    # Direct adapter upload/head/download/delete round-trip on real MinIO
    probe_key = f"minio-probe/{uuid4().hex}/trivy.sarif.gz"
    asyncio.run(adapter.upload_bytes(bucket=bucket, key=probe_key, data=dl.content))
    assert asyncio.run(adapter.head_object(bucket=bucket, key=probe_key)) is True
    assert asyncio.run(adapter.download_bytes(bucket=bucket, key=probe_key)) == dl.content
    asyncio.run(adapter.delete_object(bucket=bucket, key=probe_key))
    assert asyncio.run(adapter.head_object(bucket=bucket, key=probe_key)) is False
    with pytest.raises(StorageError, match="not found"):
        asyncio.run(adapter.download_bytes(bucket=bucket, key=probe_key))
