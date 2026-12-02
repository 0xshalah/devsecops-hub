import asyncio
import hashlib
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core import auth as auth_mod
from app.core.database import get_engine
from app.main import app
from app.models.domain import AuditLog, Finding, Service, ThreatIntelCache, Workspace
from app.services.storage_service import set_storage_adapter_override
from tests.conftest import DEFAULT_TEST_WS_ID, seed_owner_session


class _MemoryStorage:
    bucket = "sarif-archives"

    def __init__(self) -> None:
        self.saved: dict[str, bytes] = {}

    async def upload_bytes(self, *, bucket: str, key: str, data: bytes, content_type: str = "application/gzip") -> None:
        self.saved[f"{bucket}/{key}"] = data

    async def download_bytes(self, *, bucket: str, key: str) -> bytes:
        return self.saved[f"{bucket}/{key}"]

    async def delete_object(self, *, bucket: str, key: str) -> None:
        self.saved.pop(f"{bucket}/{key}", None)


def _sample_cyclonedx_16() -> dict:
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.6",
        "serialNumber": "urn:uuid:11111111-2222-4333-8444-555555555555",
        "metadata": {
            "tools": {"components": [{"name": "syft", "version": "1.18.0"}]},
            "component": {"bom-ref": "pkg:oci/payments-api@sha256:abc", "name": "payments-api"},
        },
        "components": [
            {
                "bom-ref": "pkg:npm/lodash@4.17.20",
                "name": "lodash",
                "version": "4.17.20",
                "purl": "pkg:npm/lodash@4.17.20",
                "licenses": [{"license": {"id": "MIT"}}],
                "supplier": {"name": "OpenJS Foundation"},
                "hashes": [{"alg": "SHA-256", "content": "a" * 64}],
            },
            {
                "bom-ref": "pkg:pypi/requests@2.31.0",
                "name": "requests",
                "version": "2.31.0",
                "purl": "pkg:pypi/requests@2.31.0",
                "licenses": [{"expression": "Apache-2.0"}],
            },
        ],
        "dependencies": [
            {"ref": "pkg:oci/payments-api@sha256:abc", "dependsOn": ["pkg:npm/lodash@4.17.20"]},
            {"ref": "pkg:npm/lodash@4.17.20", "dependsOn": ["pkg:pypi/requests@2.31.0"]},
        ],
        "vulnerabilities": [
            {"id": "CVE-2025-99999", "affects": [{"ref": "pkg:npm/lodash@4.17.20"}]}
        ],
    }


def _sample_spdx_23() -> dict:
    return {
        "spdxVersion": "SPDX-2.3",
        "SPDXID": "SPDXRef-DOCUMENT",
        "documentNamespace": "https://example.com/spdx/orders-api",
        "creationInfo": {"creators": ["Tool: trivy-0.58.0"]},
        "packages": [
            {
                "SPDXID": "SPDXRef-Package-lodash",
                "name": "lodash",
                "versionInfo": "4.17.20",
                "licenseConcluded": "MIT",
                "supplier": "Organization: OpenJS",
                "externalRefs": [
                    {"referenceCategory": "PACKAGE-MANAGER", "referenceType": "purl", "referenceLocator": "pkg:npm/lodash@4.17.20"}
                ],
                "checksums": [{"algorithm": "SHA256", "checksumValue": "b" * 64}],
            }
        ],
        "relationships": [
            {"spdxElementId": "SPDXRef-DOCUMENT", "relationshipType": "DESCRIBES", "relatedSpdxElement": "SPDXRef-Root"},
            {"spdxElementId": "SPDXRef-Root", "relationshipType": "DEPENDS_ON", "relatedSpdxElement": "SPDXRef-Package-lodash"},
        ],
    }


def test_cyclonedx_and_spdx_ingestion_and_cross_service_search(owner_cookies: dict[str, str]) -> None:
    storage = _MemoryStorage()
    set_storage_adapter_override(storage)
    try:
        async def _seed_ti() -> None:
            sf = async_sessionmaker(get_engine(), expire_on_commit=False)
            async with sf() as db:
                db.add(ThreatIntelCache(cve_id="CVE-2025-99999", epss_score=0.91234, in_kev=True))
                await db.commit()

        asyncio.run(_seed_ti())
        client = TestClient(app)
        digest_a = "sha256:" + "1" * 64
        digest_b = "sha256:" + "2" * 64

        r1 = client.post(
            "/api/v1/ingest/sbom",
            cookies=owner_cookies,
            json={"service_id": "payments-api", "artifact_digest": digest_a, "sbom": _sample_cyclonedx_16()},
        )
        assert r1.status_code == 201
        d1 = r1.json()
        assert d1["format"] == "cyclonedx"
        assert d1["spec_version"] == "1.6"
        assert d1["component_count"] == 2
        assert d1["correlated_vulnerabilities"][0]["cve_id"] == "CVE-2025-99999"
        assert d1["correlated_vulnerabilities"][0]["in_kev"] is True

        r2 = client.post(
            "/api/v1/ingest/sbom",
            cookies=owner_cookies,
            json={"service_id": "orders-api", "artifact_digest": digest_b, "sbom": _sample_spdx_23()},
        )
        assert r2.status_code == 201
        assert r2.json()["format"] == "spdx"
        assert r2.json()["component_count"] == 1

        # Cross-service package search should return lodash across both payments-api and orders-api
        search = client.get("/api/v1/sbom/search", params={"q": "lodash", "ecosystem": "npm"}, cookies=owner_cookies)
        assert search.status_code == 200
        services = {item["service_name"] for item in search.json()["items"]}
        assert services == {"payments-api", "orders-api"}

        # Seed a finding for CVE-2025-99999 on payments-api and verify CVE search mode
        async def _seed_finding() -> None:
            sf = async_sessionmaker(get_engine(), expire_on_commit=False)
            async with sf() as db:
                svc = (await db.execute(select(Service).where(Service.name == "payments-api"))).scalar_one()
                db.add(
                    Finding(
                        id=str(uuid4()),
                        workspace_id=DEFAULT_TEST_WS_ID,
                        service_id=svc.id,
                        fingerprint="fp-cve-99999",
                        rule_id="SCA-LODASH",
                        title="Prototype Pollution in lodash",
                        severity="critical",
                        cve_id="CVE-2025-99999",
                        in_kev=True,
                        epss_score=0.91234,
                        risk_score=96.0,
                        triage_status="open",
                    )
                )
                await db.commit()

        asyncio.run(_seed_finding())
        cve_search = client.get("/api/v1/sbom/search", params={"q": "CVE-2025-99999", "kev_only": True}, cookies=owner_cookies)
        assert cve_search.status_code == 200
        body = cve_search.json()
        assert body["mode"] == "cve"
        assert body["total"] == 1
        assert body["items"][0]["service_name"] == "payments-api"
        assert body["items"][0]["artifact_digest"] == digest_a
        assert body["items"][0]["in_kev"] is True
    finally:
        set_storage_adapter_override(None)


def test_cosign_attestation_strict_digest_validation_and_sanitization(owner_cookies: dict[str, str]) -> None:
    client = TestClient(app)
    # Mutable tag or short digest MUST be rejected with 422
    bad = client.post(
        "/api/v1/ingest/attestation",
        cookies=owner_cookies,
        json={
            "service_id": "payments-api",
            "image_ref": "ghcr.io/org/payments:latest",
            "image_digest": "sha256:not-a-valid-64-hex",
            "verification_status": "verified",
        },
    )
    assert bad.status_code == 422

    valid_digest = "sha256:" + "a" * 64
    ok = client.post(
        "/api/v1/ingest/attestation",
        cookies=owner_cookies,
        json={
            "service_id": "payments-api",
            "image_ref": "ghcr.io/org/payments:1.2.0",
            "image_digest": valid_digest,
            "verification_status": "verified",
            "signature_type": "keyless_fulcio",
            "signer_identity": "https://github.com/org/repo/.github/workflows/release.yml@refs/heads/main",
            "oidc_issuer": "https://token.actions.githubusercontent.com",
            "rekor_log_index": 123456789,
            "predicate_types": ["https://slsa.dev/provenance/v1"],
            "raw_verification_summary": {"bundle_ok": True, "private_key_pem": "-----BEGIN PRIVATE KEY-----"},
        },
    )
    assert ok.status_code == 201
    data = ok.json()
    assert data["image_digest"] == valid_digest
    assert "private_key_pem" not in data["raw_verification_summary"]

    listing = client.get("/api/v1/attestations", cookies=owner_cookies)
    assert listing.status_code == 200
    assert listing.json()["summary"]["verified"] == 1


def test_evidence_export_markdown_and_pdf_headers_and_audit(owner_cookies: dict[str, str]) -> None:
    client = TestClient(app)

    md_resp = client.get("/api/v1/evidence/export", params={"format": "markdown", "window": "30d"}, cookies=owner_cookies)
    assert md_resp.status_code == 200
    assert md_resp.headers["content-disposition"].startswith('attachment; filename="devsecops-evidence-')
    assert md_resp.headers["x-content-type-options"] == "nosniff"
    assert md_resp.headers["x-evidence-sha256"] == hashlib.sha256(md_resp.content).hexdigest()
    assert b"# DevSecOps Hub" in md_resp.content

    pdf_resp = client.get("/api/v1/evidence/export", params={"format": "pdf", "window": "30d"}, cookies=owner_cookies)
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"].startswith("application/pdf")
    assert pdf_resp.headers["content-disposition"].endswith('.pdf"')
    assert pdf_resp.headers["x-content-type-options"] == "nosniff"
    assert pdf_resp.headers["x-evidence-sha256"] == hashlib.sha256(pdf_resp.content).hexdigest()
    assert pdf_resp.content.startswith(b"%PDF-")

    async def _count_evidence_audits() -> int:
        sf = async_sessionmaker(get_engine(), expire_on_commit=False)
        async with sf() as db:
            rows = (
                await db.execute(
                    select(AuditLog).where(
                        AuditLog.workspace_id == DEFAULT_TEST_WS_ID,
                        AuditLog.action == "evidence_exported",
                    )
                )
            ).scalars().all()
            return len(rows)

    assert asyncio.run(_count_evidence_audits()) == 2


def test_evidence_schedule_creates_runs_and_downloads_report(owner_cookies: dict[str, str]) -> None:
    client = TestClient(app)

    created = client.post(
        "/api/v1/evidence/schedules",
        json={"name": "Weekly audit pack", "format": "markdown", "window": "30d", "cadence": "weekly"},
        cookies=owner_cookies,
    )
    assert created.status_code == 201, created.text
    schedule_id = created.json()["id"]
    assert created.json()["has_report"] is False

    listed = client.get("/api/v1/evidence/schedules", cookies=owner_cookies)
    assert any(item["id"] == schedule_id for item in listed.json()["items"])

    due = client.post("/api/v1/evidence/schedules/run-due", cookies=owner_cookies)
    assert due.status_code == 200, due.text
    assert due.json()["run"] == 0

    ran = client.post(f"/api/v1/evidence/schedules/{schedule_id}/run", cookies=owner_cookies)
    assert ran.status_code == 200, ran.text
    assert ran.json()["has_report"] is True
    assert ran.json()["last_sha256"]

    download = client.get(f"/api/v1/evidence/schedules/{schedule_id}/download", cookies=owner_cookies)
    assert download.status_code == 200
    assert download.content.startswith(b"# DevSecOps Hub")
    assert download.headers["x-evidence-sha256"] == ran.json()["last_sha256"]

    deleted = client.delete(f"/api/v1/evidence/schedules/{schedule_id}", cookies=owner_cookies)
    assert deleted.status_code == 204
