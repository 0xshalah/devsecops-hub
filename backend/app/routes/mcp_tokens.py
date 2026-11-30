from datetime import datetime, timedelta, timezone
import hashlib
import secrets
from typing import Any, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthContext
from app.core.database import get_db
from app.core.rbac import Permission, require_permission
from app.models.domain import MCPToken
from app.services.audit_service import append_audit_log

router = APIRouter(prefix="/api/v1", tags=["mcp-tokens"])

MCPScope = Literal["mcp:read", "mcp:trigger", "mcp:triage_propose"]


class MCPTokenCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=100)
    scopes: list[MCPScope] = Field(min_length=1, max_length=3)
    expires_in_days: int = Field(default=30, ge=1, le=365)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _serialize_token(tok: MCPToken) -> dict[str, Any]:
    now = _utcnow()
    exp = tok.expires_at if tok.expires_at.tzinfo else tok.expires_at.replace(tzinfo=timezone.utc)
    if tok.revoked_at is not None:
        status = "revoked"
    elif exp <= now:
        status = "expired"
    else:
        status = "active"
    return {
        "id": tok.id,
        "workspace_id": tok.workspace_id,
        "name": tok.name,
        "token_prefix": tok.token_prefix,
        "scopes": list(tok.scopes or []),
        "status": status,
        "expires_at": exp.isoformat(),
        "revoked_at": tok.revoked_at.isoformat() if tok.revoked_at else None,
        "last_used_at": tok.last_used_at.isoformat() if tok.last_used_at else None,
        "created_at": tok.created_at.isoformat() if tok.created_at else None,
    }


@router.get("/mcp-tokens")
async def list_mcp_tokens(
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.CONNECTORS_WRITE)),
) -> dict[str, Any]:
    rows = (
        await db.execute(
            select(MCPToken)
            .where(MCPToken.workspace_id == ctx.workspace_id)
            .order_by(desc(MCPToken.created_at))
        )
    ).scalars().all()
    return {"items": [_serialize_token(t) for t in rows]}


@router.post("/mcp-tokens", status_code=201)
async def create_mcp_token(
    req: MCPTokenCreateRequest,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.CONNECTORS_WRITE)),
) -> dict[str, Any]:
    raw_token = f"dsh_mcp_{secrets.token_urlsafe(32)}"
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    token_prefix = raw_token[:12]
    now = _utcnow()
    expires_at = now + timedelta(days=req.expires_in_days)
    unique_scopes = list(dict.fromkeys(req.scopes))

    try:
        creator_uid = str(UUID(ctx.user.id))
    except ValueError:
        creator_uid = None

    tok = MCPToken(
        id=str(uuid4()),
        workspace_id=ctx.workspace_id,
        created_by_user_id=creator_uid,
        name=req.name.strip(),
        token_prefix=token_prefix,
        token_hash=token_hash,
        scopes=unique_scopes,
        expires_at=expires_at,
        created_at=now,
    )
    db.add(tok)
    append_audit_log(
        db,
        workspace_id=ctx.workspace_id,
        action="mcp_token_created",
        resource_type="mcp_token",
        resource_id=tok.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        metadata={"name": tok.name, "scopes": unique_scopes, "expires_at": expires_at.isoformat()},
    )
    await db.commit()
    await db.refresh(tok)
    data = _serialize_token(tok)
    data["token"] = raw_token  # Returned ONCE on creation only
    return data


class MCPBulkRevokeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ids: list[str] = Field(min_length=1, max_length=200)


@router.post("/mcp-tokens/bulk-revoke")
async def bulk_revoke_mcp_tokens(
    req: MCPBulkRevokeRequest,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.CONNECTORS_WRITE)),
) -> dict[str, Any]:
    rows = (
        await db.execute(
            select(MCPToken).where(
                MCPToken.workspace_id == ctx.workspace_id,
                MCPToken.id.in_(req.ids),
                MCPToken.revoked_at.is_(None),
            )
        )
    ).scalars().all()
    now = _utcnow()
    for tok in rows:
        tok.revoked_at = now
        append_audit_log(
            db,
            workspace_id=ctx.workspace_id,
            action="mcp_token_revoked",
            resource_type="mcp_token",
            resource_id=tok.id,
            actor_id=ctx.user.id,
            actor_email=ctx.user.email,
            metadata={"name": tok.name, "bulk": True},
        )
    if rows:
        await db.commit()
    return {"revoked": [t.id for t in rows], "revoked_count": len(rows)}


@router.delete("/mcp-tokens/{token_id}")
async def revoke_mcp_token(
    token_id: str,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.CONNECTORS_WRITE)),
) -> dict[str, Any]:
    tok = (
        await db.execute(
            select(MCPToken).where(
                MCPToken.id == token_id,
                MCPToken.workspace_id == ctx.workspace_id,
            )
        )
    ).scalar_one_or_none()
    if tok is None:
        raise HTTPException(status_code=404, detail="MCP token not found")

    if tok.revoked_at is None:
        tok.revoked_at = _utcnow()
        append_audit_log(
            db,
            workspace_id=ctx.workspace_id,
            action="mcp_token_revoked",
            resource_type="mcp_token",
            resource_id=tok.id,
            actor_id=ctx.user.id,
            actor_email=ctx.user.email,
            metadata={"name": tok.name, "token_prefix": tok.token_prefix},
        )
        await db.commit()
        await db.refresh(tok)
    return _serialize_token(tok)
