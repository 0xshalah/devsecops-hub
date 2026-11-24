from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi.testclient import TestClient
import jwt

from app.core.auth import ACTIVE_WORKSPACE_COOKIE, auth_store
from app.core.config import Settings, settings
from app.main import app

client = TestClient(app)


def _make_insforge_token(
    *,
    sub: str,
    email: str = "dev@insforge.test",
    secret: str = "test-insforge-jwt-secret-2026",
    expires_delta: timedelta = timedelta(minutes=15),
) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": sub,
        "email": email,
        "name": "InsForge Tester",
        "iat": int(now.timestamp()),
        "exp": int((now + expires_delta).timestamp()),
    }
    return jwt.encode(payload, secret, algorithm="HS256")


def test_insforge_jwt_me_and_switch_workspace(monkeypatch):
    monkeypatch.setattr(settings, "insforge_jwt_secret", "test-insforge-jwt-secret-2026")
    uid = str(uuid4())
    ws_owner = auth_store.create_workspace(name="Primary SecOps", mode="personal")
    ws_audit = auth_store.create_workspace(name="Audit Org", mode="team")
    auth_store.add_membership(uid, ws_owner.id, "owner")
    auth_store.add_membership(uid, ws_audit.id, "auditor")

    token = _make_insforge_token(sub=uid, email="owner@insforge.test")
    headers = {"Authorization": f"Bearer {token}"}

    me_res = client.get("/api/v1/auth/me", headers=headers)
    assert me_res.status_code == 200
    body = me_res.json()
    assert body["user"]["id"] == uid
    assert body["active_workspace"]["id"] == ws_owner.id
    assert body["role"] == "owner"
    assert "settings:write_security" in body["permissions"]
    assert len(body["workspaces"]) == 2

    sw_res = client.post(
        "/api/v1/auth/switch-workspace",
        headers=headers,
        json={"workspace_id": ws_audit.id},
    )
    assert sw_res.status_code == 200
    sw_body = sw_res.json()
    assert sw_body["active_workspace"]["id"] == ws_audit.id
    assert sw_body["role"] == "auditor"
    assert "audit:read" in sw_body["permissions"]
    assert "settings:write_security" not in sw_body["permissions"]
    assert sw_res.cookies.get(ACTIVE_WORKSPACE_COOKIE) == ws_audit.id


def test_insforge_jwt_rejects_expired_and_bad_signature(monkeypatch):
    monkeypatch.setattr(settings, "insforge_jwt_secret", "test-insforge-jwt-secret-2026")
    uid = str(uuid4())

    expired = _make_insforge_token(sub=uid, expires_delta=timedelta(minutes=-5))
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired}"}).status_code == 401

    wrong_sig = _make_insforge_token(sub=uid, secret="wrong-secret-key")
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {wrong_sig}"}).status_code == 401

    alg_none = jwt.encode(
        {"sub": uid, "exp": int((datetime.now(timezone.utc) + timedelta(minutes=10)).timestamp())},
        "",
        algorithm="none",
    )
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {alg_none}"}).status_code == 401


def test_insforge_jwt_blocks_cross_workspace_header(monkeypatch):
    monkeypatch.setattr(settings, "insforge_jwt_secret", "test-insforge-jwt-secret-2026")
    uid = str(uuid4())
    ws_mine = auth_store.create_workspace(name="Mine")
    ws_other = auth_store.create_workspace(name="Other Tenant")
    auth_store.add_membership(uid, ws_mine.id, "developer")

    token = _make_insforge_token(sub=uid)
    res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}", "x-workspace-id": ws_other.id})
    assert res.status_code == 403


def test_database_url_normalization_and_ssl():
    insforge_cfg = Settings(
        database_url="postgresql://user:pass@db.insforge.example.com:5432/postgres?sslmode=require"
    )
    assert insforge_cfg.async_database_url == "postgresql+asyncpg://user:pass@db.insforge.example.com:5432/postgres"
    assert insforge_cfg.requires_db_ssl is True

    sqlite_cfg = Settings(database_url="sqlite+aiosqlite:///./test.db")
    assert sqlite_cfg.async_database_url == "sqlite+aiosqlite:///./test.db"
    assert sqlite_cfg.requires_db_ssl is False
