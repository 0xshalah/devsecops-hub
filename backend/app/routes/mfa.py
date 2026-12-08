"""TOTP MFA enrollment, verification, recovery codes, login challenge completion, and step-up endpoints."""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import (
    AuthContext,
    auth_store,
    issue_access_token,
    set_auth_cookies,
    utcnow,
)
from app.core.database import get_db
from app.core.rbac import Permission, get_context_permissions, require_permission
from app.models.domain import UserMFAFactor
from app.services.audit_service import append_audit_log
from app.services.mfa_service import (
    STEP_UP_TTL_SECONDS,
    build_otpauth_uri,
    decode_mfa_challenge_token,
    decrypt_totp_secret,
    encrypt_totp_secret,
    generate_recovery_codes,
    generate_totp_secret,
    issue_step_up_token,
    verify_factor_code,
    verify_totp_code,
)

router = APIRouter(prefix="/api/v1/auth/mfa", tags=["mfa"])


class MFACodeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(min_length=6, max_length=32)


class MFALoginVerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    challenge_token: str = Field(min_length=16, max_length=2048)
    code: str = Field(min_length=6, max_length=32)


def _require_uuid(raw: str) -> str:
    try:
        return str(UUID(str(raw)))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="MFA requires a valid user UUID identity") from exc


@router.get("/status")
async def mfa_status(
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.AUTH_SESSION)),
) -> dict[str, Any]:
    uid = _require_uuid(ctx.user.id)
    row = (
        await db.execute(
            select(UserMFAFactor).where(
                UserMFAFactor.workspace_id == ctx.workspace_id,
                UserMFAFactor.user_id == uid,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        return {"enabled": False, "enrolled": False, "remaining_recovery_codes": 0, "verified_at": None}
    return {
        "enabled": bool(row.enabled),
        "enrolled": True,
        "remaining_recovery_codes": len(row.recovery_codes_hashes or []),
        "verified_at": row.verified_at.isoformat() if row.verified_at else None,
    }


@router.post("/enroll")
async def mfa_enroll(
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.AUTH_SESSION)),
) -> dict[str, Any]:
    uid = _require_uuid(ctx.user.id)
    secret = generate_totp_secret()
    plain_codes, hashed_codes = generate_recovery_codes(8)
    ciphertext = encrypt_totp_secret(secret, workspace_id=ctx.workspace_id, user_id=uid)
    now = utcnow()

    row = (
        await db.execute(
            select(UserMFAFactor).where(
                UserMFAFactor.workspace_id == ctx.workspace_id,
                UserMFAFactor.user_id == uid,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        row = UserMFAFactor(
            id=str(uuid4()),
            workspace_id=ctx.workspace_id,
            user_id=uid,
            secret_ciphertext=ciphertext,
            recovery_codes_hashes=hashed_codes,
            enabled=False,
            enrolled_at=now,
            updated_at=now,
        )
        db.add(row)
    else:
        row.secret_ciphertext = ciphertext
        row.recovery_codes_hashes = hashed_codes
        row.enabled = False
        row.verified_at = None
        row.last_used_step = None
        row.updated_at = now

    append_audit_log(
        db,
        workspace_id=ctx.workspace_id,
        action="mfa.enrolled",
        resource_type="user_mfa_factor",
        resource_id=row.id,
        actor_id=uid,
        actor_email=ctx.user.email,
        metadata={"recovery_codes_issued": len(plain_codes)},
    )
    await db.commit()
    return {
        "secret": secret,
        "otpauth_uri": build_otpauth_uri(secret=secret, account_email=ctx.user.email),
        "recovery_codes": plain_codes,
        "enabled": False,
    }


@router.post("/verify")
async def mfa_verify_enrollment(
    req: MFACodeRequest,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.AUTH_SESSION)),
) -> dict[str, Any]:
    uid = _require_uuid(ctx.user.id)
    row = (
        await db.execute(
            select(UserMFAFactor).where(
                UserMFAFactor.workspace_id == ctx.workspace_id,
                UserMFAFactor.user_id == uid,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="MFA enrollment not found")
    secret = decrypt_totp_secret(row.secret_ciphertext, workspace_id=ctx.workspace_id, user_id=uid)
    matched_step = verify_totp_code(secret, req.code, last_used_step=row.last_used_step)
    if matched_step is None:
        raise HTTPException(status_code=400, detail="Invalid TOTP verification code")

    now = utcnow()
    row.enabled = True
    row.verified_at = now
    row.last_used_step = matched_step
    row.updated_at = now
    append_audit_log(
        db,
        workspace_id=ctx.workspace_id,
        action="mfa.enabled",
        resource_type="user_mfa_factor",
        resource_id=row.id,
        actor_id=uid,
        actor_email=ctx.user.email,
        metadata={},
    )
    await db.commit()
    return {"enabled": True, "verified_at": now.isoformat(), "remaining_recovery_codes": len(row.recovery_codes_hashes or [])}


@router.post("/step-up")
async def mfa_step_up(
    req: MFACodeRequest,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.AUTH_SESSION)),
) -> dict[str, Any]:
    uid = _require_uuid(ctx.user.id)
    row = (
        await db.execute(
            select(UserMFAFactor).where(
                UserMFAFactor.workspace_id == ctx.workspace_id,
                UserMFAFactor.user_id == uid,
                UserMFAFactor.enabled.is_(True),
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=400, detail="MFA is not enabled for this account")
    ok, method = await verify_factor_code(db, row, req.code)
    if not ok:
        raise HTTPException(status_code=401, detail="Invalid MFA or recovery code")
    token = issue_step_up_token(user_id=ctx.user.id, workspace_id=ctx.workspace_id, session_id=ctx.session.id)
    append_audit_log(
        db,
        workspace_id=ctx.workspace_id,
        action="mfa.step_up_verified",
        resource_type="user_mfa_factor",
        resource_id=row.id,
        actor_id=uid,
        actor_email=ctx.user.email,
        metadata={"method": method},
    )
    await db.commit()
    return {"step_up_token": token, "method": method, "expires_in_seconds": STEP_UP_TTL_SECONDS}


@router.post("/login-verify")
async def mfa_login_verify(
    req: MFALoginVerifyRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    claims = decode_mfa_challenge_token(req.challenge_token)
    user_id = str(claims["sub"])
    workspace_id = str(claims["ws"])
    user = auth_store.users.get(user_id)
    ws = auth_store.workspaces.get(workspace_id)
    mem = auth_store.memberships.get((user_id, workspace_id))
    if user is None or not user.is_active or ws is None or mem is None:
        raise HTTPException(status_code=401, detail="Account or workspace no longer active")

    row = (
        await db.execute(
            select(UserMFAFactor).where(
                UserMFAFactor.workspace_id == workspace_id,
                UserMFAFactor.user_id == user_id,
                UserMFAFactor.enabled.is_(True),
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=401, detail="MFA factor not found")

    ok, method = await verify_factor_code(db, row, req.code)
    if not ok:
        raise HTTPException(status_code=401, detail="Invalid MFA or recovery code")

    ua = request.headers.get("user-agent", "unknown")
    ip = request.client.host if request.client else "127.0.0.1"
    ses, raw_refresh = auth_store.create_session(
        user_id=user.id, workspace_id=ws.id, user_agent=ua, ip_address=ip
    )
    access = issue_access_token(user.id, ses.id, ws.id, mem.role)
    set_auth_cookies(response, access, raw_refresh)
    append_audit_log(
        db,
        workspace_id=ws.id,
        action="mfa.login_verified",
        resource_type="user_mfa_factor",
        resource_id=row.id,
        actor_id=user.id,
        actor_email=user.email,
        metadata={"method": method, "ip": ip},
    )
    await db.commit()
    ctx = AuthContext(user=user, session=ses, workspace=ws, role=mem.role)
    return {
        "user": {"id": user.id, "email": user.email, "full_name": user.full_name, "avatar_url": user.avatar_url},
        "active_workspace": {"id": ws.id, "name": ws.name, "slug": ws.slug, "mode": ws.mode, "role": mem.role},
        "workspaces": auth_store.user_workspaces(user.id),
        "role": mem.role,
        "permissions": sorted(p.value for p in get_context_permissions(ctx)),
        "mfa_verified": True,
        "method": method,
    }


@router.post("/disable")
async def mfa_disable(
    req: MFACodeRequest,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.AUTH_SESSION)),
) -> dict[str, Any]:
    uid = _require_uuid(ctx.user.id)
    row = (
        await db.execute(
            select(UserMFAFactor).where(
                UserMFAFactor.workspace_id == ctx.workspace_id,
                UserMFAFactor.user_id == uid,
                UserMFAFactor.enabled.is_(True),
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Enabled MFA factor not found")
    ok, method = await verify_factor_code(db, row, req.code)
    if not ok:
        raise HTTPException(status_code=401, detail="Invalid MFA or recovery code")
    row.enabled = False
    row.recovery_codes_hashes = []
    row.updated_at = utcnow()
    append_audit_log(
        db,
        workspace_id=ctx.workspace_id,
        action="mfa.disabled",
        resource_type="user_mfa_factor",
        resource_id=row.id,
        actor_id=uid,
        actor_email=ctx.user.email,
        metadata={"method": method},
    )
    await db.commit()
    return {"enabled": False}
