import asyncio
import base64
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import gzip
import hashlib
import json
from pathlib import Path
import time
from typing import Any
from uuid import uuid4

from fastapi.testclient import TestClient
import httpx
import jwt
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core import auth as auth_mod
from app.core.auth import ACCESS_COOKIE, auth_store, issue_access_token
from app.core.config import settings
from app.core.crypto import CredentialCipher, decode_key, generate_key
from app.core.database import get_engine
from app.core.ssrf import SSRFBlockedError, safe_request, validate_connector_url
from app.core.webhook_auth import sign_ci_webhook
from app.main import _ci_delivery_dedup, app
from app.models.domain import (
    AuditLog,
    CIConnection,
    Finding,
    PolicyGate,
    ScanRun,
    Service,
    Workspace,
    WorkspaceMembership,
    WorkspaceSettings,
)
from app.services.settings_service import get_credential_cipher, validate_ssrf_allowlist
from app.services.storage_service import build_sarif_object_key, set_storage_adapter_override

TEST_INSFORGE_JWT_SECRET = "asvs-v5-test-insforge-hs256-secret-32bytes!"
REPO_ROOT = Path(__file__).resolve().parents[2]


@dataclass
class Actor:
    user_id: str
    email: str
    role: str
    workspace_id: str
    membership_id: str
    cookies: dict[str, str]
    bearer_headers: dict[str, str]


@dataclass
class MultiTenantEnv:
    ws_a_id: str
    ws_b_id: str
    owner_a: Actor
    appsec_a: Actor
    dev_a: Actor
    auditor_a: Actor
    owner_b: Actor
    service_a_id: str
    connector_a_id: str
    policy_a_id: str
    scan_run_a_id: str
    finding_a_id: str
    service_b_id: str
    connector_b_id: str
    policy_b_id: str
    scan_run_b_id: str
    finding_b_id: str
    fake_storage: "InMemoryStorageAdapter"


class InMemoryStorageAdapter:
    def __init__(self, bucket: str = "sarif-archives") -> None:
        self.bucket = bucket
        self.objects: dict[tuple[str, str], bytes] = {}
        self.download_calls: list[tuple[str, str]] = []

    async def upload_bytes(
        self, *, bucket: str, key: str, data: bytes, content_type: str = "application/gzip"
    ) -> None:
        self.objects[(bucket, key)] = bytes(data)

    async def download_bytes(self, *, bucket: str, key: str) -> bytes:
        self.download_calls.append((bucket, key))
        if (bucket, key) not in self.objects:
            raise RuntimeError("Object not found")
        return self.objects[(bucket, key)]

    async def delete_object(self, *, bucket: str, key: str) -> None:
        self.objects.pop((bucket, key), None)


def make_insforge_jwt(
    *,
    sub: str | None,
    email: str = "user@tenant.local",
    secret: str = TEST_INSFORGE_JWT_SECRET,
    exp_delta_seconds: int = 900,
    alg: str = "HS256",
) -> str:
    now = int(time.time())
    payload: dict[str, Any] = {"email": email, "iat": now, "exp": now + exp_delta_seconds}
    if sub is not None:
        payload["sub"] = sub
    if alg == "none":
        hdr = base64.urlsafe_b64encode(json.dumps({"alg": "none", "typ": "JWT"}).encode()).rstrip(b"=").decode()
        bdy = base64.urlsafe_b64encode(json.dumps(payload).encode()).rstrip(b"=").decode()
        return f"{hdr}.{bdy}."
    return jwt.encode(payload, secret, algorithm=alg)


def tamper_jwt_signature_one_byte(token: str) -> str:
    header, payload, sig = token.split(".")
    flipped = "A" if sig[-1] != "A" else "B"
    return f"{header}.{payload}.{sig[:-1]}{flipped}"


def _minimal_sarif(rule_id: str = "SQLI-001", cve: str = "CVE-2025-12345") -> dict[str, Any]:
    return {
        "version": "2.1.0",
        "runs": [
            {
                "tool": {"driver": {"name": "semgrep", "rules": [{"id": rule_id}]}},
                "results": [
                    {
                        "ruleId": rule_id,
                        "level": "error",
                        "message": {"text": f"Potential SQL injection ({cve})"},
                        "locations": [
                            {
                                "physicalLocation": {
                                    "artifactLocation": {"uri": "app/db.py"},
                                    "region": {"startLine": 42},
                                }
                            }
                        ],
                    }
                ],
            }
        ],
    }


@pytest.fixture
def asvs_env(monkeypatch: pytest.MonkeyPatch) -> MultiTenantEnv:
    monkeypatch.setattr(settings, "insforge_jwt_secret", TEST_INSFORGE_JWT_SECRET)
    monkeypatch.setattr(settings, "api_token_hmac_secret", "asvs-ci-webhook-hmac-secret-2026")
    monkeypatch.setattr(settings, "credentials_encryption_key", generate_key())
    _ci_delivery_dedup._seen.clear()

    fake_storage = InMemoryStorageAdapter()
    set_storage_adapter_override(fake_storage)

    ws_a_id, ws_b_id = str(uuid4()), str(uuid4())
    auth_mod.auth_store.create_workspace(name="Tenant A", mode="team", workspace_id=ws_a_id)
    auth_mod.auth_store.create_workspace(name="Tenant B", mode="team", workspace_id=ws_b_id)

    def _make_actor(email: str, full_name: str, ws_id: str, role: str) -> Actor:
        uid, mem_id = str(uuid4()), str(uuid4())
        user = auth_mod.auth_store.create_user(
            email=email, full_name=full_name, password="StrongPass!2026#ASVS", user_id=uid
        )
        auth_mod.auth_store.add_membership(user.id, ws_id, role)
        ses, _ = auth_mod.auth_store.create_session(
            user_id=user.id, workspace_id=ws_id, user_agent="pytest-asvs", ip_address="127.0.0.1"
        )
        cookie_tok = issue_access_token(user.id, ses.id, ws_id, role)
        bearer_tok = make_insforge_jwt(sub=user.id, email=email)
        return Actor(
            user_id=user.id,
            email=email,
            role=role,
            workspace_id=ws_id,
            membership_id=mem_id,
            cookies={ACCESS_COOKIE: cookie_tok},
            bearer_headers={"Authorization": f"Bearer {bearer_tok}", "X-Workspace-Id": ws_id},
        )

    owner_a = _make_actor("owner.a@tenant-a.local", "Owner A", ws_a_id, "owner")
    appsec_a = _make_actor("appsec.a@tenant-a.local", "AppSec A", ws_a_id, "appsec")
    dev_a = _make_actor("dev.a@tenant-a.local", "Dev A", ws_a_id, "developer")
    auditor_a = _make_actor("auditor.a@tenant-a.local", "Auditor A", ws_a_id, "auditor")
    owner_b = _make_actor("owner.b@tenant-b.local", "Owner B", ws_b_id, "owner")

    service_a_id, connector_a_id, policy_a_id = str(uuid4()), str(uuid4()), str(uuid4())
    scan_run_a_id, finding_a_id = str(uuid4()), str(uuid4())
    service_b_id, connector_b_id, policy_b_id = str(uuid4()), str(uuid4()), str(uuid4())
    scan_run_b_id, finding_b_id = str(uuid4()), str(uuid4())

    cipher = get_credential_cipher()
    now = datetime.now(timezone.utc)

    sarif_a_gz = gzip.compress(json.dumps(_minimal_sarif("A-RULE-1")).encode("utf-8"), mtime=0)
    sarif_a_key = build_sarif_object_key(
        workspace_id=ws_a_id, service_id=service_a_id, scan_run_id=scan_run_a_id, scanner_name="semgrep"
    )
    fake_storage.objects[("sarif-archives", sarif_a_key)] = sarif_a_gz

    sarif_b_gz = gzip.compress(json.dumps(_minimal_sarif("B-RULE-1")).encode("utf-8"), mtime=0)
    sarif_b_key = build_sarif_object_key(
        workspace_id=ws_b_id, service_id=service_b_id, scan_run_id=scan_run_b_id, scanner_name="trivy"
    )
    fake_storage.objects[("sarif-archives", sarif_b_key)] = sarif_b_gz

    async def _seed_db() -> None:
        session_factory = async_sessionmaker(get_engine(), expire_on_commit=False)
        async with session_factory() as db:
            db.add_all([
                Workspace(id=ws_a_id, name="Tenant A", slug=f"tenant-a-{ws_a_id[:8]}", mode="team"),
                Workspace(id=ws_b_id, name="Tenant B", slug=f"tenant-b-{ws_b_id[:8]}", mode="team"),
                WorkspaceSettings(workspace_id=ws_a_id, max_risk_acceptance_days=90),
                WorkspaceSettings(workspace_id=ws_b_id, max_risk_acceptance_days=90),
                WorkspaceMembership(id=owner_a.membership_id, workspace_id=ws_a_id, user_id=owner_a.user_id, role="owner"),
                WorkspaceMembership(id=appsec_a.membership_id, workspace_id=ws_a_id, user_id=appsec_a.user_id, role="appsec"),
                WorkspaceMembership(id=dev_a.membership_id, workspace_id=ws_a_id, user_id=dev_a.user_id, role="developer"),
                WorkspaceMembership(id=auditor_a.membership_id, workspace_id=ws_a_id, user_id=auditor_a.user_id, role="auditor"),
                WorkspaceMembership(id=owner_b.membership_id, workspace_id=ws_b_id, user_id=owner_b.user_id, role="owner"),
                Service(id=service_a_id, workspace_id=ws_a_id, name="payments-api-a", exposure="internet_facing"),
                Service(id=service_b_id, workspace_id=ws_b_id, name="billing-api-b", exposure="internet_facing"),
                CIConnection(
                    id=connector_a_id, workspace_id=ws_a_id, provider="github",
                    display_name="Tenant A GitHub", base_url="https://api.github.com",
                    credentials_ciphertext=cipher.encrypt("ghp_tenant_a_super_secret_token_999", workspace_id=ws_a_id, connector_id=connector_a_id),
                ),
                CIConnection(
                    id=connector_b_id, workspace_id=ws_b_id, provider="gitlab",
                    display_name="Tenant B GitLab", base_url="https://gitlab.example.com",
                    credentials_ciphertext=cipher.encrypt("glpat_tenant_b_super_secret_token_888", workspace_id=ws_b_id, connector_id=connector_b_id),
                ),
                PolicyGate(id=policy_a_id, workspace_id=ws_a_id, name="Tenant A Gate", decision="pass", fail_closed=True, rules_json={"block_on_kev": True}, enabled=True, evaluated_at=now),
                PolicyGate(id=policy_b_id, workspace_id=ws_b_id, name="Tenant B Gate", decision="pass", fail_closed=True, rules_json={"block_on_kev": True}, enabled=True, evaluated_at=now),
                ScanRun(
                    id=scan_run_a_id, workspace_id=ws_a_id, service_id=service_a_id, ci_connection_id=connector_a_id,
                    external_run_id="run-a-001", scanner_name="semgrep", branch="main", commit_sha="aaaa1111", status="completed",
                    sarif_storage_bucket="sarif-archives", sarif_storage_key=sarif_a_key,
                    sarif_sha256=hashlib.sha256(sarif_a_gz).hexdigest(), sarif_size_bytes=len(sarif_a_gz),
                    sarif_archive_status="archived", sarif_archived_at=now,
                ),
                ScanRun(
                    id=scan_run_b_id, workspace_id=ws_b_id, service_id=service_b_id, ci_connection_id=connector_b_id,
                    external_run_id="run-b-001", scanner_name="trivy", branch="main", commit_sha="bbbb2222", status="completed",
                    sarif_storage_bucket="sarif-archives", sarif_storage_key=sarif_b_key,
                    sarif_sha256=hashlib.sha256(sarif_b_gz).hexdigest(), sarif_size_bytes=len(sarif_b_gz),
                    sarif_archive_status="archived", sarif_archived_at=now,
                ),
                Finding(
                    id=finding_a_id, workspace_id=ws_a_id, service_id=service_a_id,
                    first_scan_run_id=scan_run_a_id, latest_scan_run_id=scan_run_a_id,
                    fingerprint="fp-tenant-a-001", scanner_name="semgrep", rule_id="A-RULE-1",
                    title="Tenant A SQL Injection", file_path="src/payments.py", start_line=18,
                    severity="high", cvss_score=8.1, risk_score=82.5, risk_tier="high", priority_band="P1_HIGH", triage_status="open",
                ),
                Finding(
                    id=finding_b_id, workspace_id=ws_b_id, service_id=service_b_id,
                    first_scan_run_id=scan_run_b_id, latest_scan_run_id=scan_run_b_id,
                    fingerprint="fp-tenant-b-001", scanner_name="trivy", rule_id="B-RULE-1",
                    title="Tenant B Secret Leak", file_path="src/billing.py", start_line=9,
                    severity="critical", cvss_score=9.4, risk_score=95.0, risk_tier="critical", priority_band="P0_CRITICAL", triage_status="open",
                ),
            ])
            await db.commit()

    asyncio.run(_seed_db())
    try:
        yield MultiTenantEnv(
            ws_a_id=ws_a_id, ws_b_id=ws_b_id,
            owner_a=owner_a, appsec_a=appsec_a, dev_a=dev_a, auditor_a=auditor_a, owner_b=owner_b,
            service_a_id=service_a_id, connector_a_id=connector_a_id, policy_a_id=policy_a_id,
            scan_run_a_id=scan_run_a_id, finding_a_id=finding_a_id,
            service_b_id=service_b_id, connector_b_id=connector_b_id, policy_b_id=policy_b_id,
            scan_run_b_id=scan_run_b_id, finding_b_id=finding_b_id,
            fake_storage=fake_storage,
        )
    finally:
        set_storage_adapter_override(None)


# ---------------------------------------------------------------------------
# 1. ASVS V3, V7, V9, V14 â€” Auth, JWT Hardening & CORS
# ---------------------------------------------------------------------------
@pytest.mark.security
class TestASVSAuthJWTAndCORS:
    def test_auth_me_rejects_missing_credentials(self, asvs_env: MultiTenantEnv) -> None:
        client = TestClient(app)
        resp = client.get("/api/v1/auth/me")
        assert resp.status_code == 401
        body = resp.text.lower()
        assert "traceback" not in body
        assert TEST_INSFORGE_JWT_SECRET.lower() not in body

    @pytest.mark.parametrize(
        "token_kind",
        ["tampered_signature", "alg_none", "expired", "empty_sub", "invalid_sub"],
    )
    def test_auth_me_rejects_invalid_insforge_jwts(self, asvs_env: MultiTenantEnv, token_kind: str) -> None:
        client = TestClient(app)
        valid_token = make_insforge_jwt(sub=asvs_env.owner_a.user_id, email=asvs_env.owner_a.email)
        if token_kind == "tampered_signature":
            bad_token = tamper_jwt_signature_one_byte(valid_token)
        elif token_kind == "alg_none":
            bad_token = make_insforge_jwt(sub=asvs_env.owner_a.user_id, alg="none")
        elif token_kind == "expired":
            bad_token = make_insforge_jwt(sub=asvs_env.owner_a.user_id, exp_delta_seconds=-120)
        elif token_kind == "empty_sub":
            bad_token = make_insforge_jwt(sub="")
        else:
            bad_token = make_insforge_jwt(sub="not-a-valid-uuid")

        resp = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {bad_token}"})
        assert resp.status_code == 401
        body_text = resp.text.lower()
        assert "traceback" not in body_text
        assert "secret" not in body_text
        assert TEST_INSFORGE_JWT_SECRET.lower() not in body_text

    def test_cors_blocks_untrusted_origin_and_wildcard_with_credentials(self, asvs_env: MultiTenantEnv) -> None:
        client = TestClient(app)
        preflight = client.options(
            "/api/v1/auth/me",
            headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"},
        )
        acao = preflight.headers.get("access-control-allow-origin")
        assert acao != "https://evil.example"
        assert acao != "*"

        allowed = client.options(
            "/api/v1/auth/me",
            headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "GET"},
        )
        assert allowed.headers.get("access-control-allow-origin") == "http://localhost:3000"
        assert allowed.headers.get("access-control-allow-credentials") == "true"

    @pytest.mark.parametrize(
        "next_payload",
        ["https://evil.example", "//evil.example", "/\\evil.example", "javascript:alert(1)"],
    )
    def test_auth_endpoints_do_not_open_redirect_on_next_param(
        self, asvs_env: MultiTenantEnv, next_payload: str
    ) -> None:
        client = TestClient(app)
        resp = client.get(
            "/api/v1/auth/me",
            params={"next": next_payload},
            headers=asvs_env.owner_a.bearer_headers,
            follow_redirects=False,
        )
        assert resp.status_code == 200
        assert "location" not in {k.lower() for k in resp.headers.keys()}

    def test_oauth_invite_only_denies_uninvited_sso_user_and_logs_audit(
        self, asvs_env: MultiTenantEnv, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(settings, "allow_self_signup", False)
        client = TestClient(app)
        stranger_uid = str(uuid4())
        stranger_token = make_insforge_jwt(sub=stranger_uid, email="stranger@external.example")
        headers = {"Authorization": f"Bearer {stranger_token}", "X-Auth-Flow": "oauth"}

        resp = client.post("/api/v1/auth/ensure-workspace", headers=headers)
        assert resp.status_code == 403
        assert resp.json().get("detail") == "Invite required for this workspace"

        denied_events = [
            e for e in auth_store.audit_logs
            if e.get("action") == "oauth_login_denied" and e.get("target_id") == stranger_uid
        ]
        assert len(denied_events) >= 1

    def test_oauth_auto_provisions_workspace_when_self_signup_enabled(
        self, asvs_env: MultiTenantEnv, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(settings, "allow_self_signup", True)
        client = TestClient(app)
        sso_uid = str(uuid4())
        sso_token = make_insforge_jwt(sub=sso_uid, email="new-sso@company.example")
        headers = {"Authorization": f"Bearer {sso_token}", "X-Auth-Flow": "oauth"}

        resp = client.post("/api/v1/auth/ensure-workspace", headers=headers)
        assert resp.status_code == 200
        payload = resp.json()
        assert payload["user"]["id"] == sso_uid
        assert payload["active_workspace"]["role"] == "owner"

        success_events = [
            e for e in auth_store.audit_logs
            if e.get("action") == "oauth_login_success" and e.get("actor_id") == sso_uid
        ]
        assert len(success_events) >= 1


# ---------------------------------------------------------------------------
# 2. ASVS V8, OWASP API3/API5 â€” RBAC, SoD, Mass Assignment & Last-Owner Guard
# ---------------------------------------------------------------------------
@pytest.mark.security
class TestASVSRBACAndSoD:
    def test_developer_direct_http_bypass_blocked(self, asvs_env: MultiTenantEnv) -> None:
        client = TestClient(app)
        h = asvs_env.dev_a.bearer_headers
        assert client.get("/api/v1/connectors", headers=h).status_code == 403
        assert (
            client.post(
                "/api/v1/connectors",
                headers=h,
                json={
                    "provider": "github",
                    "display_name": "Rogue",
                    "base_url": "https://api.github.com",
                    "token": "ghp_12345678",
                },
            ).status_code
            == 403
        )
        assert client.get("/api/v1/audit-logs", headers=h).status_code == 403
        assert client.get("/api/v1/settings", headers=h).status_code == 403
        assert client.patch("/api/v1/settings", headers=h, json={"timezone": "UTC"}).status_code == 403
        assert (
            client.post("/api/v1/policies", headers=h, json={"name": "Bypass", "fail_closed": False}).status_code
            == 403
        )

    def test_services_rbac_anti_idor_and_audit_trail(self, asvs_env: MultiTenantEnv) -> None:
        client = TestClient(app)
        # All 4 roles can read workspace services
        for actor in (asvs_env.owner_a, asvs_env.appsec_a, asvs_env.dev_a, asvs_env.auditor_a):
            res = client.get("/api/v1/services", headers=actor.bearer_headers)
            assert res.status_code == 200
            ids = [item["id"] for item in res.json()["items"]]
            assert asvs_env.service_a_id in ids
            assert asvs_env.service_b_id not in ids

        # Developer and Auditor cannot create or patch services (403)
        for actor in (asvs_env.dev_a, asvs_env.auditor_a):
            assert (
                client.post(
                    "/api/v1/services",
                    headers=actor.bearer_headers,
                    json={"name": "unauthorized-svc", "exposure_tier": "staging"},
                ).status_code
                == 403
            )
            assert (
                client.patch(
                    f"/api/v1/services/{asvs_env.service_a_id}",
                    headers=actor.bearer_headers,
                    json={"exposure_tier": "dev"},
                ).status_code
                == 403
            )

        # Invalid exposure_tier rejected with 422
        assert (
            client.post(
                "/api/v1/services",
                headers=asvs_env.appsec_a.bearer_headers,
                json={"name": "bad-tier-svc", "exposure_tier": "public_wild"},
            ).status_code
            == 422
        )

        # AppSec can create, Owner can patch, duplicate returns 409
        created = client.post(
            "/api/v1/services",
            headers=asvs_env.appsec_a.bearer_headers,
            json={"name": "Checkout Gateway", "exposure_tier": "internet_facing_prod", "repo_url": "https://github.com/org/checkout"},
        )
        assert created.status_code == 201
        new_svc_id = created.json()["id"]
        assert created.json()["slug"] == "checkout-gateway"

        dup = client.post(
            "/api/v1/services",
            headers=asvs_env.owner_a.bearer_headers,
            json={"name": "checkout-gateway", "exposure_tier": "staging"},
        )
        assert dup.status_code == 409

        patched = client.patch(
            f"/api/v1/services/{new_svc_id}",
            headers=asvs_env.owner_a.bearer_headers,
            json={"exposure_tier": "internal_prod"},
        )
        assert patched.status_code == 200
        assert patched.json()["exposure_tier"] == "internal_prod"

        # Cross-tenant PATCH returns 404 (anti-IDOR)
        cross = client.patch(
            f"/api/v1/services/{asvs_env.service_b_id}",
            headers=asvs_env.owner_a.bearer_headers,
            json={"exposure_tier": "dev"},
        )
        assert cross.status_code == 404

        # Audit logs recorded both service_created and service_updated
        logs = client.get("/api/v1/audit-logs", headers=asvs_env.owner_a.bearer_headers).json()["items"]
        actions = {row["action"] for row in logs}
        assert "service_created" in actions
        assert "service_updated" in actions

    def test_segregation_of_duties_on_finding_triage(self, asvs_env: MultiTenantEnv) -> None:
        client = TestClient(app)
        fid = asvs_env.finding_a_id

        assert (
            client.patch(
                f"/api/v1/findings/{fid}/triage",
                headers=asvs_env.dev_a.bearer_headers,
                json={"status": "in_progress", "triage_reason": "Fixing query parameterization"},
            ).status_code
            == 200
        )
        assert (
            client.patch(
                f"/api/v1/findings/{fid}/triage",
                headers=asvs_env.dev_a.bearer_headers,
                json={"status": "resolved", "triage_reason": "Merged PR #42"},
            ).status_code
            == 200
        )

        for forbidden_status in ("false_positive", "risk_accepted"):
            resp = client.patch(
                f"/api/v1/findings/{fid}/triage",
                headers=asvs_env.dev_a.bearer_headers,
                json={
                    "status": forbidden_status,
                    "triage_reason": "Trying to self-waive",
                    "risk_accepted_until": (datetime.now(timezone.utc) + timedelta(days=15)).isoformat(),
                },
            )
            assert resp.status_code == 403

        valid_until = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
        assert (
            client.patch(
                f"/api/v1/findings/{fid}/triage",
                headers=asvs_env.appsec_a.bearer_headers,
                json={
                    "status": "risk_accepted",
                    "triage_reason": "Compensating WAF control verified",
                    "risk_accepted_until": valid_until,
                },
            ).status_code
            == 200
        )
        assert (
            client.patch(
                f"/api/v1/findings/{fid}/triage",
                headers=asvs_env.owner_a.bearer_headers,
                json={"status": "false_positive", "triage_reason": "Static taint path unreachable"},
            ).status_code
            == 200
        )

        too_far = (datetime.now(timezone.utc) + timedelta(days=120)).isoformat()
        resp_too_far = client.patch(
            f"/api/v1/findings/{fid}/triage",
            headers=asvs_env.appsec_a.bearer_headers,
            json={
                "status": "risk_accepted",
                "triage_reason": "Attempting 120d waiver",
                "risk_accepted_until": too_far,
            },
        )
        assert resp_too_far.status_code == 422

    def test_settings_split_guard_atomic_mass_assignment_block(self, asvs_env: MultiTenantEnv) -> None:
        client = TestClient(app)
        ok_resp = client.patch(
            "/api/v1/settings",
            headers=asvs_env.appsec_a.bearer_headers,
            json={"sla_targets_days": {"kev": 5, "P0_CRITICAL": 5, "P1_HIGH": 14, "P2_MEDIUM": 30, "P3_LOW": 90}},
        )
        assert ok_resp.status_code == 200
        assert ok_resp.json()["sla_targets_days"]["kev"] == 5

        for smuggled in (
            {
                "sla_targets_days": {"kev": 1, "P0_CRITICAL": 1, "P1_HIGH": 14, "P2_MEDIUM": 30, "P3_LOW": 90},
                "allow_private_connector_hosts": ["10.0.0.10"],
            },
            {
                "sla_targets_days": {"kev": 2, "P0_CRITICAL": 2, "P1_HIGH": 14, "P2_MEDIUM": 30, "P3_LOW": 90},
                "raw_sarif_retention_days": 365,
            },
        ):
            resp = client.patch("/api/v1/settings", headers=asvs_env.appsec_a.bearer_headers, json=smuggled)
            assert resp.status_code == 403

        check = client.get("/api/v1/settings", headers=asvs_env.owner_a.bearer_headers).json()
        assert check["sla_targets_days"]["kev"] == 5
        assert check["allow_private_connector_hosts"] == []
        assert check["raw_sarif_retention_days"] == 90

    @pytest.mark.parametrize(
        "method,path_template,body",
        [
            ("POST", "/api/v1/connectors", {"provider": "github", "display_name": "X", "base_url": "https://api.github.com", "token": "ghp_12345678"}),
            ("PATCH", "/api/v1/connectors/{connector_a_id}", {"display_name": "Mutated"}),
            ("DELETE", "/api/v1/connectors/{connector_a_id}", None),
            ("POST", "/api/v1/policies", {"name": "New", "fail_closed": True}),
            ("PATCH", "/api/v1/policies/{policy_a_id}", {"fail_closed": False}),
            ("DELETE", "/api/v1/policies/{policy_a_id}", None),
            ("PATCH", "/api/v1/settings", {"timezone": "UTC"}),
            ("POST", "/api/v1/settings/retention/run", None),
            ("PATCH", "/api/v1/findings/{finding_a_id}/triage", {"status": "in_progress", "triage_reason": "Nope"}),
            ("POST", "/api/v1/members", {"user_id": "00000000-0000-4000-8000-000000000099", "role": "developer"}),
            ("PATCH", "/api/v1/members/{dev_mem_id}", {"role": "owner"}),
            ("DELETE", "/api/v1/members/{dev_mem_id}", None),
            ("POST", "/api/v1/scan-runs/trigger", {"service_id": "{service_a_id}", "branch": "main"}),
            ("POST", "/api/v1/ingest/sarif", {"service_id": "payments-api-a", "sarif": {"version": "2.1.0", "runs": []}}),
        ],
    )
    def test_auditor_strict_read_only_across_all_mutations(
        self, asvs_env: MultiTenantEnv, method: str, path_template: str, body: dict[str, Any] | None
    ) -> None:
        client = TestClient(app)
        path = path_template.format(
            connector_a_id=asvs_env.connector_a_id,
            policy_a_id=asvs_env.policy_a_id,
            finding_a_id=asvs_env.finding_a_id,
            dev_mem_id=asvs_env.dev_a.membership_id,
        )
        payload = (
            {k: (v.format(service_a_id=asvs_env.service_a_id) if isinstance(v, str) else v) for k, v in body.items()}
            if body is not None
            else None
        )
        resp = client.request(method, path, headers=asvs_env.auditor_a.bearer_headers, json=payload)
        assert resp.status_code == 403

    def test_last_owner_guard_blocks_self_demotion_and_removal(self, asvs_env: MultiTenantEnv) -> None:
        client = TestClient(app)
        mem_id = asvs_env.owner_a.membership_id
        assert (
            client.patch(f"/api/v1/members/{mem_id}", headers=asvs_env.owner_a.bearer_headers, json={"role": "appsec"}).status_code
            in {400, 409}
        )
        assert (
            client.delete(f"/api/v1/members/{mem_id}", headers=asvs_env.owner_a.bearer_headers).status_code
            in {400, 409}
        )


# ---------------------------------------------------------------------------
# 3. ASVS V8, OWASP API1 â€” Anti-IDOR 404 Matrix & Tenant Isolation
# ---------------------------------------------------------------------------
@pytest.mark.security
class TestASVSAntiIDORAndTenantIsolation:
    @pytest.mark.parametrize(
        "method,path_template,body",
        [
            ("GET", "/api/v1/findings/{finding_b_id}", None),
            ("PATCH", "/api/v1/findings/{finding_b_id}/triage", {"status": "in_progress", "triage_reason": "IDOR"}),
            ("GET", "/api/v1/connectors/{connector_b_id}", None),
            # `name` is the real PATCH field; `display_name` is rejected by extra="forbid" (422)
            ("PATCH", "/api/v1/connectors/{connector_b_id}", {"name": "Hijacked"}),
            ("DELETE", "/api/v1/connectors/{connector_b_id}", None),
            ("GET", "/api/v1/scan-runs/{scan_run_b_id}", None),
            ("GET", "/api/v1/scan-runs/{scan_run_b_id}/sarif", None),
            ("PATCH", "/api/v1/policies/{policy_b_id}", {"fail_closed": False}),
            ("DELETE", "/api/v1/policies/{policy_b_id}", None),
            ("PATCH", "/api/v1/members/{owner_b_mem_id}", {"role": "auditor"}),
            ("DELETE", "/api/v1/members/{owner_b_mem_id}", None),
        ],
    )
    def test_cross_tenant_resource_access_returns_404_not_403(
        self, asvs_env: MultiTenantEnv, method: str, path_template: str, body: dict[str, Any] | None
    ) -> None:
        client = TestClient(app)
        path = path_template.format(
            finding_b_id=asvs_env.finding_b_id,
            connector_b_id=asvs_env.connector_b_id,
            scan_run_b_id=asvs_env.scan_run_b_id,
            policy_b_id=asvs_env.policy_b_id,
            owner_b_mem_id=asvs_env.owner_b.membership_id,
        )
        resp = client.request(method, path, headers=asvs_env.owner_a.bearer_headers, json=body)
        assert resp.status_code == 404

    def test_workspace_header_spoofing_cannot_access_tenant_b(self, asvs_env: MultiTenantEnv) -> None:
        client = TestClient(app)
        spoofed = {
            "Authorization": asvs_env.owner_a.bearer_headers["Authorization"],
            "X-Workspace-Id": asvs_env.ws_b_id,
        }
        resp = client.get("/api/v1/findings", headers=spoofed)
        assert resp.status_code in {200, 403}
        if resp.status_code == 200:
            assert asvs_env.finding_b_id not in {item["id"] for item in resp.json().get("items", [])}

    def test_list_endpoints_never_leak_cross_tenant_records(self, asvs_env: MultiTenantEnv) -> None:
        client = TestClient(app)
        h = asvs_env.owner_a.bearer_headers
        assert asvs_env.finding_b_id not in {x["id"] for x in client.get("/api/v1/findings", headers=h).json()["items"]}
        assert asvs_env.connector_b_id not in {x["id"] for x in client.get("/api/v1/connectors", headers=h).json()["items"]}
        assert asvs_env.scan_run_b_id not in {x["id"] for x in client.get("/api/v1/scan-runs", headers=h).json()["items"]}
        assert asvs_env.policy_b_id not in {x["id"] for x in client.get("/api/v1/policies", headers=h).json()["items"]}


# ---------------------------------------------------------------------------
# 4. ASVS V13, OWASP API7 â€” SSRF Guard, Obfuscated IPs, DNS Rebinding & Redirects
# ---------------------------------------------------------------------------
@pytest.mark.security
class TestASVSSSRFGuardAndRedirects:
    @pytest.mark.parametrize(
        "url,resolved_ips",
        [
            ("https://169.254.169.254/latest/meta-data/", ["169.254.169.254"]),
            ("https://[::ffff:169.254.169.254]/", ["::ffff:169.254.169.254"]),
            ("https://[fe80::1]/", ["fe80::1"]),
            ("https://[fd00:ec2::254]/", ["fd00:ec2::254"]),
            ("https://127.0.0.1/admin", ["127.0.0.1"]),
            ("https://[::1]/admin", ["::1"]),
            ("https://10.0.0.5/api", ["10.0.0.5"]),
            ("https://172.16.0.5/api", ["172.16.0.5"]),
            ("https://192.168.1.10/api", ["192.168.1.10"]),
            ("https://0.0.0.0/", ["0.0.0.0"]),
            ("https://2852039166/latest/meta-data/", ["93.184.216.34"]),
            ("https://0xa9fea9fe/latest/meta-data/", ["93.184.216.34"]),
            ("https://0251.0376.0251.0376/latest/meta-data/", ["93.184.216.34"]),
            ("https://2130706433/", ["93.184.216.34"]),
            ("file:///etc/passwd", ["93.184.216.34"]),
            ("gopher://127.0.0.1:6379/_INFO", ["127.0.0.1"]),
            ("http://api.github.com/repos", ["140.82.121.6"]),
        ],
    )
    def test_ssrf_blocks_metadata_private_obfuscated_and_non_https(
        self, url: str, resolved_ips: list[str]
    ) -> None:
        with pytest.raises(SSRFBlockedError):
            validate_connector_url(url, resolver=lambda _h, _p: resolved_ips)

    def test_ssrf_blocks_dns_rebinding_mixed_public_and_internal_records(self) -> None:
        with pytest.raises(SSRFBlockedError):
            validate_connector_url(
                "https://rebind.evil.example/api",
                resolver=lambda _h, _p: ["93.184.216.34", "169.254.169.254"],
            )
        with pytest.raises(SSRFBlockedError):
            validate_connector_url(
                "https://rebind-rfc1918.evil.example/api",
                resolver=lambda _h, _p: ["93.184.216.34", "10.0.0.12"],
            )

    def test_ssrf_allowlist_permits_explicit_private_host_but_never_metadata(self) -> None:
        target = validate_connector_url(
            "https://gitlab.internal.corp/api/v4",
            allow_private_hosts=["gitlab.internal.corp"],
            resolver=lambda _h, _p: ["10.20.30.40"],
        )
        assert target.pinned_ip == "10.20.30.40"

        with pytest.raises(SSRFBlockedError):
            validate_connector_url(
                "https://metadata.google.internal/computeMetadata/v1/",
                allow_private_hosts=["metadata.google.internal", "169.254.0.0/16"],
                resolver=lambda _h, _p: ["169.254.169.254"],
            )
        with pytest.raises(SSRFBlockedError):
            validate_ssrf_allowlist(["169.254.169.254/32"])
        with pytest.raises(SSRFBlockedError):
            validate_ssrf_allowlist(["metadata.google.internal"])

    @pytest.mark.asyncio
    async def test_ssrf_safe_request_blocks_3xx_redirect_to_metadata(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        seen_urls: list[str] = []

        async def _fake_handler(request: httpx.Request) -> httpx.Response:
            seen_urls.append(str(request.url))
            return httpx.Response(302, headers={"Location": "http://169.254.169.254/latest/meta-data/"})

        transport = httpx.MockTransport(_fake_handler)
        orig_async_client = httpx.AsyncClient

        def _patched_client(*args: Any, **kwargs: Any) -> httpx.AsyncClient:
            kwargs["transport"] = transport
            return orig_async_client(*args, **kwargs)

        monkeypatch.setattr(httpx, "AsyncClient", _patched_client)

        with pytest.raises(SSRFBlockedError, match="Redirect"):
            await safe_request(
                "GET",
                "https://public.example.com/hook",
                resolver=lambda _h, _p: ["93.184.216.34"],
            )
        assert len(seen_urls) == 1
        assert "169.254.169.254" not in seen_urls[0]


# ---------------------------------------------------------------------------
# 5. ASVS V5, V12 â€” Storage Path Traversal, Size Cap & Safe Download Headers
# ---------------------------------------------------------------------------
@pytest.mark.security
class TestASVSStorageTraversalAndDownload:
    @pytest.mark.parametrize(
        "bad_scanner",
        ["../../etc/passwd", "../other-tenant", "semgrep/../../x", "trivy\\..\\evil", "semgrep\x00.sarif"],
    )
    def test_ingest_sarif_rejects_traversal_scanner_names(
        self, asvs_env: MultiTenantEnv, bad_scanner: str
    ) -> None:
        client = TestClient(app)
        resp = client.post(
            "/api/v1/ingest/sarif",
            headers=asvs_env.owner_a.bearer_headers,
            json={"service_id": "payments-api-a", "scanner_name": bad_scanner, "sarif": _minimal_sarif()},
        )
        assert resp.status_code == 422

    def test_build_sarif_object_key_neutralizes_traversal(self) -> None:
        key = build_sarif_object_key(
            workspace_id="ws-a", service_id="../../svc", scan_run_id="../run-1", scanner_name="..\\..\\trivy"
        )
        assert ".." not in key
        assert "\\" not in key
        assert key.startswith("ws-a/")

    def test_ingest_sarif_enforces_payload_size_limit(
        self, asvs_env: MultiTenantEnv, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(settings, "max_sarif_upload_bytes", 512)
        client = TestClient(app)
        huge_sarif = _minimal_sarif()
        huge_sarif["runs"][0]["results"][0]["message"]["text"] = "A" * 2048
        resp = client.post(
            "/api/v1/ingest/sarif",
            headers=asvs_env.owner_a.bearer_headers,
            json={"service_id": "payments-api-a", "scanner_name": "semgrep", "sarif": huge_sarif},
        )
        assert resp.status_code == 413

    def test_sarif_download_sets_safe_headers_and_logs_audit(self, asvs_env: MultiTenantEnv) -> None:
        client = TestClient(app)
        resp = client.get(
            f"/api/v1/scan-runs/{asvs_env.scan_run_a_id}/sarif",
            headers=asvs_env.owner_a.bearer_headers,
        )
        assert resp.status_code == 200
        assert resp.headers.get("content-type", "").startswith("application/gzip")
        cd = resp.headers.get("content-disposition", "")
        assert cd.startswith("attachment; filename=")
        assert ".." not in cd
        assert resp.headers.get("x-content-type-options") == "nosniff"
        parsed = json.loads(gzip.decompress(resp.content).decode("utf-8"))
        assert parsed["version"] == "2.1.0"

        async def _count_audit() -> int:
            session_factory = async_sessionmaker(get_engine(), expire_on_commit=False)
            async with session_factory() as db:
                rows = (
                    await db.execute(
                        select(AuditLog).where(
                            AuditLog.workspace_id == asvs_env.ws_a_id,
                            AuditLog.action == "sarif_downloaded",
                            AuditLog.resource_id == asvs_env.scan_run_a_id,
                        )
                    )
                ).scalars().all()
                return len(rows)

        assert asyncio.run(_count_audit()) == 1

    def test_cross_tenant_sarif_download_blocked_without_storage_read(self, asvs_env: MultiTenantEnv) -> None:
        client = TestClient(app)
        before_calls = len(asvs_env.fake_storage.download_calls)
        resp = client.get(
            f"/api/v1/scan-runs/{asvs_env.scan_run_b_id}/sarif",
            headers=asvs_env.owner_a.bearer_headers,
        )
        assert resp.status_code == 404
        assert len(asvs_env.fake_storage.download_calls) == before_calls


# ---------------------------------------------------------------------------
# 6. ASVS V6, V11, V13 â€” AES-256-GCM AAD, Secret Masking & Webhook Anti-Replay
# ---------------------------------------------------------------------------
@pytest.mark.security
class TestASVSCryptoMaskingAndWebhookReplay:
    def test_aes_256_gcm_aad_binding_nonce_uniqueness_and_tamper_rejection(self) -> None:
        key = decode_key(generate_key())
        cipher = CredentialCipher({"v1": key}, active_version="v1")

        ct1 = cipher.encrypt("super-secret-pat", workspace_id="ws-a", connector_id="conn-a")
        ct2 = cipher.encrypt("super-secret-pat", workspace_id="ws-a", connector_id="conn-a")
        assert ct1.startswith("v1:")
        assert ct1 != ct2
        assert cipher.decrypt(ct1, workspace_id="ws-a", connector_id="conn-a") == "super-secret-pat"

        with pytest.raises(Exception):
            cipher.decrypt(ct1, workspace_id="ws-b", connector_id="conn-a")
        with pytest.raises(Exception):
            cipher.decrypt(ct1, workspace_id="ws-a", connector_id="conn-b")

        raw = bytearray(base64.urlsafe_b64decode(ct1.split(":", 1)[1]))
        raw[-1] ^= 0x01
        tampered = "v1:" + base64.urlsafe_b64encode(bytes(raw)).decode("ascii")
        with pytest.raises(Exception):
            cipher.decrypt(tampered, workspace_id="ws-a", connector_id="conn-a")

    def test_connector_and_settings_never_leak_plaintext_secrets(self, asvs_env: MultiTenantEnv) -> None:
        client = TestClient(app)
        h = asvs_env.owner_a.bearer_headers

        detail = client.get(f"/api/v1/connectors/{asvs_env.connector_a_id}", headers=h)
        assert detail.status_code == 200
        assert "ghp_tenant_a_super_secret_token_999" not in detail.text
        assert "credentials_ciphertext" not in detail.text

        listing = client.get("/api/v1/connectors", headers=h)
        assert listing.status_code == 200
        assert "ghp_tenant_a_super_secret_token_999" not in listing.text

        secret_val = "whsec_very_sensitive_signing_secret_2026"
        patched = client.patch("/api/v1/settings", headers=h, json={"webhook_signing_secret": secret_val})
        assert patched.status_code == 200
        assert secret_val not in patched.text
        assert "****" in patched.json()["webhook_signing_secret_masked"]

    def test_ci_webhook_hmac_signature_timestamp_skew_and_replay_protection(
        self, asvs_env: MultiTenantEnv
    ) -> None:
        client = TestClient(app)
        secret = settings.api_token_hmac_secret
        payload_obj = {
            "service_id": "payments-api-a",
            "scanner_name": "semgrep",
            "external_run_id": "ci-hmac-run-001",
            "git_sha": "deadbeef001",
            "sarif": _minimal_sarif(),
        }
        raw_body = json.dumps(payload_obj).encode("utf-8")
        now_ts = int(time.time())
        valid_sig = sign_ci_webhook(raw_body, now_ts, secret)
        base_headers = {**asvs_env.owner_a.bearer_headers, "Content-Type": "application/json"}

        bad_sig = client.post(
            "/api/v1/ingest/sarif",
            content=raw_body,
            headers={
                **base_headers,
                "X-DSH-Signature": valid_sig[:-2] + ("ff" if valid_sig.endswith("00") else "00"),
                "X-DSH-Timestamp": str(now_ts),
                "X-DSH-Delivery-Id": "deliv-bad-sig",
            },
        )
        assert bad_sig.status_code == 401

        stale_ts = now_ts - 600
        stale_sig = sign_ci_webhook(raw_body, stale_ts, secret)
        stale_resp = client.post(
            "/api/v1/ingest/sarif",
            content=raw_body,
            headers={
                **base_headers,
                "X-DSH-Signature": stale_sig,
                "X-DSH-Timestamp": str(stale_ts),
                "X-DSH-Delivery-Id": "deliv-stale",
            },
        )
        assert stale_resp.status_code == 401

        ok_resp = client.post(
            "/api/v1/ingest/sarif",
            content=raw_body,
            headers={
                **base_headers,
                "X-DSH-Signature": valid_sig,
                "X-DSH-Timestamp": str(now_ts),
                "X-DSH-Delivery-Id": "deliv-unique-001",
            },
        )
        assert ok_resp.status_code == 200

        replay_resp = client.post(
            "/api/v1/ingest/sarif",
            content=raw_body,
            headers={
                **base_headers,
                "X-DSH-Signature": valid_sig,
                "X-DSH-Timestamp": str(now_ts),
                "X-DSH-Delivery-Id": "deliv-unique-001",
            },
        )
        assert replay_resp.status_code == 409


# ---------------------------------------------------------------------------
# 7. ASVS V8, V14 â€” Static Defense-in-Depth RLS & Realtime SQL Migration Guard
# ---------------------------------------------------------------------------
@pytest.mark.security
class TestASVSStaticRLSMigrationGuard:
    def test_migrations_enable_rls_on_all_tenant_tables(self) -> None:
        migrations_dir = REPO_ROOT / "migrations"
        sql_files = sorted(migrations_dir.glob("*.sql"))
        assert sql_files, "Expected SQL migration files in migrations/"
        combined_sql = "\n".join(f.read_text(encoding="utf-8") for f in sql_files).lower()

        required_rls_tables = [
            "workspaces",
            "workspace_memberships",
            "workspace_settings",
            "ci_connections",
            "services",
            "scan_runs",
            "findings",
            "risk_scores",
            "policy_gates",
            "audit_logs",
        ]
        for table in required_rls_tables:
            assert (
                f"alter table public.{table} enable row level security" in combined_sql
                or f"alter table {table} enable row level security" in combined_sql
            ), f"Missing ENABLE ROW LEVEL SECURITY for {table}"

    def test_realtime_migration_enforces_read_only_select_policy(self) -> None:
        rt_file = REPO_ROOT / "migrations" / "20261124122500_batch3-realtime-and-sarif-storage.sql"
        assert rt_file.exists(), "Missing Batch 3 Realtime & Storage migration"
        sql = rt_file.read_text(encoding="utf-8").lower()
        assert "enable row level security" in sql
        assert "scan_runs_channel_select" in sql
        assert "for select" in sql
        assert "for insert" not in sql
        assert "for update" not in sql
        assert "for delete" not in sql
        assert "for all" not in sql

    def test_hardened_rls_migration_forbids_permissive_using_true(self) -> None:
        harden_file = REPO_ROOT / "migrations" / "20261124003104_harden-rls-control-plane.sql"
        assert harden_file.exists(), "Missing hardened RLS migration"
        sql = harden_file.read_text(encoding="utf-8").lower()
        assert "using (true)" not in sql

    def test_phase2_supply_chain_migration_enables_rls_and_blocks_client_writes(self) -> None:
        p2_file = REPO_ROOT / "migrations" / "20261124140000_phase2-sbom-cosign-supply-chain.sql"
        assert p2_file.exists(), "Missing Phase 2 Supply Chain migration"
        sql = p2_file.read_text(encoding="utf-8").lower()
        for tbl in ("sbom_documents", "sbom_components", "artifact_attestations"):
            assert f"alter table public.{tbl} enable row level security" in sql
            assert f"revoke insert, update, delete on public.{tbl} from authenticated" in sql
        assert "for insert" not in sql
        assert "for update" not in sql
        assert "for delete" not in sql
        assert "using (true)" not in sql


# ---------------------------------------------------------------------------
# 8. Phase 2 Supply Chain & Evidence â€” RBAC & Cross-Tenant Anti-IDOR 404
# ---------------------------------------------------------------------------
@pytest.mark.security
class TestASVSPhase2SupplyChainAndEvidence:
    def test_evidence_export_rbac_blocks_developer_and_allows_auditor(
        self, asvs_env: MultiTenantEnv
    ) -> None:
        client = TestClient(app)
        dev_resp = client.get(
            "/api/v1/evidence/export",
            params={"format": "markdown"},
            headers=asvs_env.dev_a.bearer_headers,
        )
        assert dev_resp.status_code == 403

        aud_resp = client.get(
            "/api/v1/evidence/export",
            params={"format": "markdown"},
            headers=asvs_env.auditor_a.bearer_headers,
        )
        assert aud_resp.status_code == 200
        assert aud_resp.headers.get("x-content-type-options") == "nosniff"

        aud_sbom_write = client.post(
            "/api/v1/ingest/sbom",
            headers=asvs_env.auditor_a.bearer_headers,
            json={
                "service_id": "payments-api-a",
                "sbom": {"bomFormat": "CycloneDX", "specVersion": "1.6", "components": []},
            },
        )
        assert aud_sbom_write.status_code == 403

    def test_cross_tenant_sbom_and_attestation_return_404(self, asvs_env: MultiTenantEnv) -> None:
        client = TestClient(app)
        # Tenant B ingests an SBOM and a Cosign attestation
        sbom_b = client.post(
            "/api/v1/ingest/sbom",
            headers=asvs_env.owner_b.bearer_headers,
            json={
                "service_id": asvs_env.service_b_id,
                "sbom": {"bomFormat": "CycloneDX", "specVersion": "1.6", "components": [{"name": "openssl", "version": "3.0.1"}]},
            },
        )
        assert sbom_b.status_code == 201
        sbom_b_id = sbom_b.json()["id"]

        att_b = client.post(
            "/api/v1/ingest/attestation",
            headers=asvs_env.owner_b.bearer_headers,
            json={
                "service_id": asvs_env.service_b_id,
                "image_ref": "ghcr.io/tenant-b/billing:1.0.0",
                "image_digest": "sha256:" + "c" * 64,
                "verification_status": "verified",
            },
        )
        assert att_b.status_code == 201
        att_b_id = att_b.json()["id"]

        # Tenant A MUST get 404 (Anti-IDOR) for Tenant B's SBOM and Attestation
        assert client.get(f"/api/v1/sbom/documents/{sbom_b_id}", headers=asvs_env.owner_a.bearer_headers).status_code == 404
        assert client.get(f"/api/v1/attestations/{att_b_id}", headers=asvs_env.owner_a.bearer_headers).status_code == 404


# ---------------------------------------------------------------------------
# 9. Phase 3 MCP Tokens & Outbound Notifiers â€” SSRF, Anti-IDOR 404 & Static RLS
# ---------------------------------------------------------------------------
@pytest.mark.security
class TestASVSPhase3MCPAndNotifiers:
    @pytest.mark.parametrize(
        "bad_url",
        [
            "https://169.254.169.254/latest/meta-data/",
            "https://127.0.0.1/hook",
            "https://2852039166/hook",
            "http://hooks.slack.com/services/T/B/X",
        ],
    )
    def test_notifier_create_blocks_ssrf_webhook_urls(
        self, asvs_env: MultiTenantEnv, bad_url: str
    ) -> None:
        client = TestClient(app)
        resp = client.post(
            "/api/v1/notifiers",
            headers=asvs_env.owner_a.bearer_headers,
            json={
                "provider": "slack",
                "name": "SSRF Attempt",
                "config": {"webhook_url": bad_url},
            },
        )
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_notifier_send_blocks_302_redirect_ssrf(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from app.notifiers.providers import AlertEvent, SlackNotifier

        async def _redirect_handler(_req: httpx.Request) -> httpx.Response:
            return httpx.Response(302, headers={"Location": "http://169.254.169.254/latest/meta-data/"})

        transport = httpx.MockTransport(_redirect_handler)
        orig_client = httpx.AsyncClient
        monkeypatch.setattr(httpx, "AsyncClient", lambda *a, **kw: orig_client(*a, **{**kw, "transport": transport}))

        notifier = SlackNotifier("https://hooks.slack.com/services/T/B/X", resolver=lambda _h, _p: ["54.192.0.1"])
        ev = AlertEvent(event_type="test_alert", workspace_name="W", service_name="S", title="T", summary="M")
        with pytest.raises(SSRFBlockedError):
            await notifier.send(ev)

    def test_cross_tenant_mcp_token_and_notifier_return_404(
        self, asvs_env: MultiTenantEnv, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from app.services import notification_service as ns

        monkeypatch.setattr(ns, "_default_resolver", lambda _h, _p: ["54.192.0.1"])
        client = TestClient(app)

        tok_b = client.post(
            "/api/v1/mcp-tokens",
            headers=asvs_env.owner_b.bearer_headers,
            json={"name": "tenant-b-mcp", "scopes": ["mcp:read"], "expires_in_days": 7},
        )
        assert tok_b.status_code == 201
        tok_b_id = tok_b.json()["id"]

        ch_b = client.post(
            "/api/v1/notifiers",
            headers=asvs_env.owner_b.bearer_headers,
            json={
                "provider": "discord",
                "name": "Tenant B Discord",
                "config": {"webhook_url": "https://discord.com/api/webhooks/123/secret"},
            },
        )
        assert ch_b.status_code == 201
        ch_b_id = ch_b.json()["id"]

        # Tenant A MUST receive 404 (Anti-IDOR)
        h_a = asvs_env.owner_a.bearer_headers
        assert client.delete(f"/api/v1/mcp-tokens/{tok_b_id}", headers=h_a).status_code == 404
        assert client.patch(f"/api/v1/notifiers/{ch_b_id}", headers=h_a, json={"is_enabled": False}).status_code == 404
        assert client.delete(f"/api/v1/notifiers/{ch_b_id}", headers=h_a).status_code == 404
        assert client.post(f"/api/v1/notifiers/{ch_b_id}/test-alert", headers=h_a).status_code == 404

    def test_phase3_migration_enables_rls_and_revokes_all_client_access(self) -> None:
        p3_file = REPO_ROOT / "migrations" / "20261124150000_phase3-mcp-tokens-and-notifiers.sql"
        assert p3_file.exists(), "Missing Phase 3 MCP & Notifiers migration"
        sql = p3_file.read_text(encoding="utf-8").lower()
        for tbl in ("mcp_tokens", "notification_channels"):
            assert f"alter table public.{tbl} enable row level security" in sql
            assert f"revoke all on public.{tbl} from anon, authenticated" in sql
        assert "using (true)" not in sql


# ---------------------------------------------------------------------------
# 10. Multi-Workspace Creation & In-App Notifications â€” Tenant Isolation & RLS
# ---------------------------------------------------------------------------
@pytest.mark.security
class TestASVSWorkspacesAndInAppNotifications:
    def test_create_workspace_is_isolated_from_other_tenants(self, asvs_env: MultiTenantEnv) -> None:
        client = TestClient(app)
        created = client.post(
            "/api/v1/workspaces",
            headers=asvs_env.owner_a.bearer_headers,
            json={"name": "Platform Core", "timezone": "Asia/Jakarta", "switch_active": False},
        )
        assert created.status_code == 201
        new_ws_id = created.json()["id"]

        # Tenant B owner MUST receive 404 (Anti-IDOR) when attempting to rename Tenant A's new workspace
        cross_patch = client.patch(
            f"/api/v1/workspaces/{new_ws_id}",
            headers=asvs_env.owner_b.bearer_headers,
            json={"name": "Hijacked Workspace"},
        )
        assert cross_patch.status_code == 404

    def test_in_app_notifications_cross_tenant_returns_404(self, asvs_env: MultiTenantEnv) -> None:
        client = TestClient(app)
        created = client.post(
            "/api/v1/workspaces",
            headers=asvs_env.owner_b.bearer_headers,
            json={"name": "Tenant B Isolated", "switch_active": False},
        )
        assert created.status_code == 201
        b_ws_id = created.json()["id"]
        # The route persists membership to SQL only, while bearer auth resolves
        # workspaces from the in-memory store in the no-Postgres test path.
        auth_store.create_workspace(name="Tenant B Isolated", mode="team", workspace_id=b_ws_id)
        auth_store.add_membership(asvs_env.owner_b.user_id, b_ws_id, "owner")

        notifs_b = client.get(
            "/api/v1/notifications",
            headers={**asvs_env.owner_b.bearer_headers, "X-Workspace-Id": b_ws_id},
        )
        assert notifs_b.status_code == 200
        items_b = notifs_b.json().get("items", [])
        assert len(items_b) >= 1
        notif_b_id = items_b[0]["id"]

        # Tenant A MUST receive 404 when reading/deleting Tenant B's notification
        assert (
            client.post(f"/api/v1/notifications/{notif_b_id}/read", headers=asvs_env.owner_a.bearer_headers).status_code
            == 404
        )
        assert (
            client.delete(f"/api/v1/notifications/{notif_b_id}", headers=asvs_env.owner_a.bearer_headers).status_code
            == 404
        )

    def test_in_app_notifications_migration_enables_rls_and_revokes_client_access(self) -> None:
        notif_file = REPO_ROOT / "migrations" / "20261125204500_in-app-notifications.sql"
        assert notif_file.exists(), "Missing in_app_notifications migration"
        sql = notif_file.read_text(encoding="utf-8").lower()
        assert "alter table public.in_app_notifications enable row level security" in sql
        assert "revoke all on table public.in_app_notifications from anon, authenticated" in sql
        assert "using (true)" not in sql
