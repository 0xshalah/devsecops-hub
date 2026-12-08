"""RFC 6238 TOTP MFA, one-time recovery codes, login challenge, and step-up verification."""

from __future__ import annotations

import base64
from datetime import timedelta
import hashlib
import hmac
import secrets
import struct
import time
from typing import Any
from urllib.parse import quote
from uuid import UUID

from fastapi import HTTPException, Request
import jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthContext, utcnow
from app.core.config import settings
from app.models.domain import UserMFAFactor
from app.services.settings_service import get_credential_cipher

TOTP_STEP_SECONDS = 30
TOTP_DIGITS = 6
STEP_UP_TTL_SECONDS = 300
CHALLENGE_TTL_SECONDS = 300


def _normalize_uuid(val: str | None) -> str | None:
    if not val:
        return None
    try:
        return str(UUID(str(val)))
    except ValueError:
        return None


def generate_totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def _decode_b32(secret: str) -> bytes:
    cleaned = secret.strip().replace(" ", "").upper()
    pad = (-len(cleaned)) % 8
    return base64.b32decode(cleaned + ("=" * pad), casefold=True)


def totp_code(secret: str, *, for_time: int | None = None, step: int = TOTP_STEP_SECONDS) -> str:
    ts = int(time.time()) if for_time is None else int(for_time)
    counter = ts // step
    key = _decode_b32(secret)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    binary = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(binary % (10**TOTP_DIGITS)).zfill(TOTP_DIGITS)


def verify_totp_code(
    secret: str,
    code: str,
    *,
    last_used_step: int | None = None,
    window: int = 1,
    now_ts: int | None = None,
) -> int | None:
    cleaned = "".join(ch for ch in str(code) if ch.isdigit())
    if len(cleaned) != TOTP_DIGITS:
        return None
    ts = int(time.time()) if now_ts is None else int(now_ts)
    base_step = ts // TOTP_STEP_SECONDS
    for delta in range(-window, window + 1):
        step_val = base_step + delta
        if last_used_step is not None and step_val <= last_used_step:
            continue
        expected = totp_code(secret, for_time=step_val * TOTP_STEP_SECONDS)
        if hmac.compare_digest(cleaned, expected):
            return step_val
    return None


def build_otpauth_uri(*, secret: str, account_email: str, issuer: str = "DevSecOps Hub") -> str:
    label = quote(f"{issuer}:{account_email}")
    iss = quote(issuer)
    return f"otpauth://totp/{label}?secret={secret}&issuer={iss}&digits={TOTP_DIGITS}&period={TOTP_STEP_SECONDS}"


def hash_recovery_code(raw_code: str) -> str:
    normalized = raw_code.strip().upper().replace("-", "").replace(" ", "")
    return hashlib.sha256(f"dsh_recovery_v1:{normalized}".encode("utf-8")).hexdigest()


def generate_recovery_codes(count: int = 8) -> tuple[list[str], list[str]]:
    plain: list[str] = []
    hashed: list[str] = []
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    for _ in range(count):
        raw = "".join(secrets.choice(alphabet) for _ in range(12))
        formatted = f"{raw[:4]}-{raw[4:8]}-{raw[8:]}"
        plain.append(formatted)
        hashed.append(hash_recovery_code(formatted))
    return plain, hashed


def consume_recovery_code(stored_hashes: list[str], candidate: str) -> tuple[bool, list[str]]:
    cand_hash = hash_recovery_code(candidate)
    matched_idx = -1
    for idx, stored in enumerate(stored_hashes):
        if hmac.compare_digest(str(stored), cand_hash):
            matched_idx = idx
    if matched_idx < 0:
        return False, list(stored_hashes)
    remaining = [h for idx, h in enumerate(stored_hashes) if idx != matched_idx]
    return True, remaining


def encrypt_totp_secret(secret: str, *, workspace_id: str, user_id: str) -> str:
    return get_credential_cipher().encrypt(secret, workspace_id=workspace_id, connector_id=f"mfa:{user_id}")


def decrypt_totp_secret(ciphertext: str, *, workspace_id: str, user_id: str) -> str:
    return get_credential_cipher().decrypt(ciphertext, workspace_id=workspace_id, connector_id=f"mfa:{user_id}")


def issue_mfa_challenge_token(*, user_id: str, workspace_id: str) -> str:
    now = utcnow()
    payload = {
        "sub": user_id,
        "ws": workspace_id,
        "type": "mfa_challenge",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=CHALLENGE_TTL_SECONDS)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def decode_mfa_challenge_token(token: str) -> dict[str, Any]:
    try:
        claims = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired MFA challenge") from exc
    if claims.get("type") != "mfa_challenge" or not claims.get("sub") or not claims.get("ws"):
        raise HTTPException(status_code=401, detail="Malformed MFA challenge token")
    return claims


def issue_step_up_token(*, user_id: str, workspace_id: str, session_id: str) -> str:
    now = utcnow()
    payload = {
        "sub": user_id,
        "ws": workspace_id,
        "sid": session_id,
        "type": "mfa_step_up",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=STEP_UP_TTL_SECONDS)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def verify_step_up_token(token: str, *, user_id: str, workspace_id: str, session_id: str) -> bool:
    try:
        claims = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        return False
    return (
        claims.get("type") == "mfa_step_up"
        and str(claims.get("sub")) == str(user_id)
        and str(claims.get("ws")) == str(workspace_id)
        and str(claims.get("sid")) == str(session_id)
    )


async def get_enabled_mfa_factor(db: AsyncSession, *, workspace_id: str, user_id: str) -> UserMFAFactor | None:
    norm_uid = _normalize_uuid(user_id)
    norm_ws = _normalize_uuid(workspace_id)
    if not norm_uid or not norm_ws:
        return None
    return (
        await db.execute(
            select(UserMFAFactor).where(
                UserMFAFactor.workspace_id == norm_ws,
                UserMFAFactor.user_id == norm_uid,
                UserMFAFactor.enabled.is_(True),
            )
        )
    ).scalar_one_or_none()


async def verify_factor_code(
    db: AsyncSession, factor: UserMFAFactor, code: str
) -> tuple[bool, str]:
    """Verify TOTP or one-time recovery code. Returns (ok, method)."""
    secret = decrypt_totp_secret(
        factor.secret_ciphertext, workspace_id=factor.workspace_id, user_id=factor.user_id
    )
    matched_step = verify_totp_code(secret, code, last_used_step=factor.last_used_step)
    if matched_step is not None:
        factor.last_used_step = matched_step
        factor.updated_at = utcnow()
        await db.flush()
        return True, "totp"

    used, remaining = consume_recovery_code(list(factor.recovery_codes_hashes or []), code)
    if used:
        factor.recovery_codes_hashes = remaining
        factor.updated_at = utcnow()
        await db.flush()
        return True, "recovery_code"
    return False, "none"


async def require_step_up_if_mfa_enabled(request: Request, db: AsyncSession, ctx: AuthContext) -> None:
    factor = await get_enabled_mfa_factor(db, workspace_id=ctx.workspace_id, user_id=ctx.user.id)
    if factor is None:
        return
    step_token = (request.headers.get("x-step-up-token") or "").strip()
    if step_token and verify_step_up_token(
        step_token, user_id=ctx.user.id, workspace_id=ctx.workspace_id, session_id=ctx.session.id
    ):
        return
    raw_code = (request.headers.get("x-mfa-code") or "").strip()
    if raw_code:
        ok, _method = await verify_factor_code(db, factor, raw_code)
        if ok:
            return
    raise HTTPException(
        status_code=403,
        detail="MFA step-up verification required for this sensitive action",
        headers={"X-Step-Up-Required": "true"},
    )
