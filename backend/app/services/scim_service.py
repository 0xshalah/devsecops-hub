"""SCIM 2.0 provisioning helpers and session revocation logic."""

from __future__ import annotations

import hashlib
import secrets
from typing import Any
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import auth_store, utcnow
from app.models.domain import SCIMGroup, SCIMToken, SCIMUser, WorkspaceMembership
from app.services.audit_service import append_audit_log

SCIM_USER_SCHEMA = "urn:ietf:params:scim:schemas:core:2.0:User"
SCIM_GROUP_SCHEMA = "urn:ietf:params:scim:schemas:core:2.0:Group"
SCIM_LIST_SCHEMA = "urn:ietf:params:scim:api:messages:2.0:ListResponse"
ALLOWED_SCIM_ROLES = frozenset({"appsec", "developer", "auditor"})


def scim_user_json(row: SCIMUser) -> dict[str, Any]:
    return {
        "schemas": [SCIM_USER_SCHEMA],
        "id": row.id,
        "externalId": row.external_id,
        "userName": row.user_name,
        "displayName": row.display_name,
        "active": bool(row.active),
        "role": row.role,
        "meta": {"resourceType": "User", "lastModified": row.updated_at.isoformat() if row.updated_at else None},
    }


def scim_group_json(row: SCIMGroup) -> dict[str, Any]:
    return {
        "schemas": [SCIM_GROUP_SCHEMA],
        "id": row.id,
        "externalId": row.external_id,
        "displayName": row.display_name,
        "mappedRole": row.mapped_role,
        "members": [{"value": mid} for mid in (row.member_ids_json or [])],
        "meta": {"resourceType": "Group", "lastModified": row.updated_at.isoformat() if row.updated_at else None},
    }


def revoke_user_sessions(user_id: str) -> int:
    now = utcnow()
    revoked = 0
    user = auth_store.users.get(user_id)
    if user is not None:
        user.is_active = False
    for ses in auth_store.sessions.values():
        if ses.user_id == user_id and ses.revoked_at is None:
            ses.revoked_at = now
            revoked += 1
    return revoked


async def authenticate_scim_bearer(db: AsyncSession, auth_header: str) -> SCIMToken:
    header = auth_header.strip()
    if not header.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="SCIM bearer token required")
    raw = header[7:].strip()
    if not raw.startswith("dsh_scim_"):
        raise HTTPException(status_code=401, detail="Invalid SCIM bearer token")
    token_hash = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    tok = (
        await db.execute(
            select(SCIMToken).where(SCIMToken.token_hash == token_hash, SCIMToken.revoked_at.is_(None))
        )
    ).scalar_one_or_none()
    if tok is None:
        raise HTTPException(status_code=401, detail="Invalid or revoked SCIM token")
    tok.last_used_at = utcnow()
    return tok


async def provision_scim_user(
    db: AsyncSession,
    *,
    tok: SCIMToken,
    user_name: str,
    display_name: str | None,
    external_id: str | None,
    active: bool,
    raw_role: str,
) -> SCIMUser:
    email = user_name.strip().lower()
    role = raw_role.strip().lower() if raw_role.strip().lower() in ALLOWED_SCIM_ROLES else "developer"
    existing = (
        await db.execute(
            select(SCIMUser).where(SCIMUser.workspace_id == tok.workspace_id, SCIMUser.user_name == email)
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(status_code=409, detail="SCIM user already exists in workspace")

    uid = auth_store.users_by_email.get(email)
    if uid is None:
        user_rec = auth_store.create_user(
            email=email,
            full_name=(display_name or email.split("@")[0]).strip(),
            password=f"Scim!{secrets.token_urlsafe(18)}",
            user_id=str(uuid4()),
        )
        uid = user_rec.id
    auth_store.users[uid].is_active = bool(active)
    if tok.workspace_id in auth_store.workspaces:
        auth_store.add_membership(uid, tok.workspace_id, role)

    now = utcnow()
    mem = (
        await db.execute(
            select(WorkspaceMembership).where(
                WorkspaceMembership.workspace_id == tok.workspace_id, WorkspaceMembership.user_id == uid
            )
        )
    ).scalar_one_or_none()
    if mem is None:
        db.add(
            WorkspaceMembership(
                id=str(uuid4()), workspace_id=tok.workspace_id, user_id=uid, role=role, created_at=now, updated_at=now
            )
        )
    row = SCIMUser(
        id=str(uuid4()),
        workspace_id=tok.workspace_id,
        user_id=uid,
        external_id=external_id,
        user_name=email,
        display_name=(display_name or email).strip(),
        role=role,
        active=bool(active),
        created_at=now,
        updated_at=now,
    )
    db.add(row)
    append_audit_log(
        db,
        workspace_id=tok.workspace_id,
        action="scim.user_provisioned",
        resource_type="scim_user",
        resource_id=row.id,
        actor_type="system",
        actor_email=f"scim:{tok.name}",
        metadata={"user_name": email, "role": role, "active": row.active},
    )
    await db.commit()
    await db.refresh(row)
    return row


def extract_scim_patch_fields(
    *, active: bool | None, display_name: str | None, role: str | None, operations: list[dict[str, Any]] | None
) -> tuple[bool | None, str | None, str | None]:
    for op in operations or []:
        path = str(op.get("path") or "").lower()
        val = op.get("value")
        if path == "active" and isinstance(val, bool):
            active = val
        elif path == "displayname" and isinstance(val, str):
            display_name = val
        elif path == "role" and isinstance(val, str):
            role = val
        elif not path and isinstance(val, dict):
            if isinstance(val.get("active"), bool):
                active = val["active"]
            if isinstance(val.get("displayName"), str):
                display_name = val["displayName"]
    return active, display_name, role
