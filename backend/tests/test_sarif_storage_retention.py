import asyncio
from datetime import timedelta
import gzip
import hashlib
import json
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import update

from app.core.auth import auth_store
from app.core.database import get_session_factory
from app.main import app
from app.models.domain import ScanRun
from app.services.settings_service import utcnow
from app.services.storage_service import StorageError, set_storage_adapter_override
from tests.conftest import DEFAULT_TEST_WS_ID, seed_owner_session

client = TestClient(app)


class FakePrivateStorage:
    def __init__(self, *, fail_uploads: bool = False) -> None:
        self.bucket = "sarif-archives"
        self.fail_uploads = fail_uploads
        self.objects: dict[tuple[str, str], bytes] = {}
        self.upload_calls = 0

    async def upload_bytes(self, *, bucket: str, key: str, data: bytes, content_type: str = "application/gzip") -> None:
        self.upload_calls += 1
        if self.fail_uploads:
            raise StorageError("Storage upload timed out")
        self.objects[(bucket, key)] = data

    async def download_bytes(self, *, bucket: str, key: str) -> bytes:
        if (bucket, key) not in self.objects:
            raise StorageError("Storage download failed (HTTP 404)")
        return self.objects[(bucket, key)]

    async def delete_object(self, *, bucket: str, key: str) -> None:
        self.objects.pop((bucket, key), None)


def _sample_sarif() -> dict:
    return {
        "version": "2.1.0",
        "runs": [
            {
                "tool": {"driver": {"name": "trivy", "rules": [{"id": "CVE-2026-48710", "properties": {"security-severity": "9.1"}}]}},
                "results": [
                    {
                        "ruleId": "CVE-2026-48710",
                        "message": {"text": "KEV vulnerability"},
                        "locations": [{"physicalLocation": {"artifactLocation": {"uri": "requirements.txt"}, "region": {"startLine": 5}}}],
                    }
                ],
            }
        ],
    }


def test_sarif_gzip_upload_sha256_download_rbac_anti_idor_and_audit(owner_cookies):
    fake = FakePrivateStorage()
    set_storage_adapter_override(fake)
    try:
        payload = {
            "service_id": "tollgate-api",
            "exposure": "internet_facing_prod",
            "external_run_id": "run-sarif-01",
            "git_sha": "deadbeef01",
            "scanner_name": "trivy",
            "sarif": _sample_sarif(),
            "kev_cves": ["CVE-2026-48710"],
        }
        res = client.post("/api/v1/ingest/sarif", json=payload, cookies=owner_cookies)
        assert res.status_code == 200
        body = res.json()
        assert body["sarif_archive_status"] == "archived"
        assert body["sarif_sha256"]
        assert body["sarif_size_bytes"] > 0
        assert fake.upload_calls == 1

        replay = client.post("/api/v1/ingest/sarif", json=payload, cookies=owner_cookies)
        assert replay.status_code == 200
        assert replay.json()["idempotent_replay"] is True
        assert fake.upload_calls == 1

        run_id = body["scan_run_id"]
        dl = client.get(f"/api/v1/scan-runs/{run_id}/sarif", cookies=owner_cookies)
        assert dl.status_code == 200
        assert "attachment;" in dl.headers.get("content-disposition", "")
        assert dl.headers.get("x-content-type-options") == "nosniff"
        assert hashlib.sha256(dl.content).hexdigest() == body["sarif_sha256"]
        decompressed = json.loads(gzip.decompress(dl.content).decode("utf-8"))
        assert decompressed["version"] == "2.1.0"

        logs = client.get("/api/v1/audit-logs", cookies=owner_cookies).json()["items"]
        assert any(a["action"] == "sarif_downloaded" and a["resource_id"] == run_id for a in logs)

        other_cookies = seed_owner_session(
            auth_store, email="other@tenant.test", workspace_id=str(uuid4()), role="owner"
        )
        assert client.get(f"/api/v1/scan-runs/{run_id}/sarif", cookies=other_cookies).status_code == 404
    finally:
        set_storage_adapter_override(None)


def test_storage_timeout_marks_failed_without_failing_policy_gate(owner_cookies):
    fake = FakePrivateStorage(fail_uploads=True)
    set_storage_adapter_override(fake)
    try:
        payload = {
            "service_id": "tollgate-api",
            "exposure": "internet_facing_prod",
            "external_run_id": "run-sarif-timeout",
            "git_sha": "cafebabe99",
            "scanner_name": "trivy",
            "sarif": _sample_sarif(),
            "kev_cves": ["CVE-2026-48710"],
        }
        res = client.post("/api/v1/ingest/sarif", json=payload, cookies=owner_cookies)
        assert res.status_code == 200
        body = res.json()
        assert body["gate"]["decision"] == "FAIL"
        assert body["sarif_archive_status"] == "failed"
    finally:
        set_storage_adapter_override(None)


def test_retention_pruning_deletes_expired_archives_preserves_findings(owner_cookies):
    fake = FakePrivateStorage()
    set_storage_adapter_override(fake)
    try:
        payload = {
            "service_id": "tollgate-api",
            "exposure": "internet_facing_prod",
            "external_run_id": "run-old-01",
            "git_sha": "oldsha001",
            "scanner_name": "trivy",
            "sarif": _sample_sarif(),
            "kev_cves": ["CVE-2026-48710"],
        }
        res = client.post("/api/v1/ingest/sarif", json=payload, cookies=owner_cookies)
        assert res.status_code == 200
        run_id = res.json()["scan_run_id"]
        assert len(fake.objects) == 1

        async def _backdate():
            async with get_session_factory()() as db:
                await db.execute(
                    update(ScanRun)
                    .where(ScanRun.id == run_id)
                    .values(sarif_archived_at=utcnow() - timedelta(days=120))
                )
                await db.commit()

        asyncio.run(_backdate())

        appsec_cookies = seed_owner_session(
            auth_store, email="appsec@devsecops.local", workspace_id=DEFAULT_TEST_WS_ID, role="appsec"
        )
        assert client.post("/api/v1/settings/retention/run", cookies=appsec_cookies).status_code == 403

        prune = client.post("/api/v1/settings/retention/run", cookies=owner_cookies)
        assert prune.status_code == 200
        assert prune.json()["pruned_count"] == 1
        assert len(fake.objects) == 0

        assert client.get(f"/api/v1/scan-runs/{run_id}/sarif", cookies=owner_cookies).status_code == 404
        assert client.get("/api/v1/findings", cookies=owner_cookies).json()["total"] == 1
        runs = client.get("/api/v1/scan-runs", cookies=owner_cookies).json()["items"]
        assert runs[0]["sarif_archive_status"] == "pruned"
    finally:
        set_storage_adapter_override(None)
