"""Runtime feature flag evaluation, deterministic canary bucketing, and API enforcement (R4)."""

from __future__ import annotations

import hashlib
import re
from typing import Any
from uuid import uuid4

from fastapi import Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthContext, get_active_workspace
from app.core.database import get_db
from app.models.domain import FeatureFlag
from app.services.audit_service import append_audit_log
from app.services.settings_service import utcnow

_FLAG_KEY_RE = re.compile(r"^[a-z][a-z0-9_.-]{1,63}$")


def normalize_flag_key(raw: str) -> str:
    key = raw.strip().lower()
    if not _FLAG_KEY_RE.fullmatch(key):
        raise HTTPException(status_code=422, detail="Invalid feature flag key")
    return key


def deterministic_bucket(workspace_id: str, flag_key: str, subject_id: str) -> int:
    digest = hashlib.sha256(f"{workspace_id}:{flag_key}:{subject_id}".encode("utf-8")).hexdigest()
    return int(digest[:8], 16) % 100


def evaluate_flag_row(
    row: FeatureFlag | None,
    *,
    workspace_id: str,
    flag_key: str,
    subject_id: str,
) -> dict[str, Any]:
    bucket = deterministic_bucket(workspace_id, flag_key, subject_id)
    if row is None or not row.enabled or row.rollout_percentage <= 0:
        active = False
        enabled = bool(row.enabled) if row else False
        pct = int(row.rollout_percentage) if row else 0
    elif row.rollout_percentage >= 100:
        active = True
        enabled = True
        pct = 100
    else:
        enabled = True
        pct = int(row.rollout_percentage)
        active = bucket < pct
    return {
        "flag_key": flag_key,
        "enabled": enabled,
        "rollout_percentage": pct,
        "subject_id": subject_id,
        "bucket": bucket,
        "active": active,
    }


def serialize_flag(row: FeatureFlag) -> dict[str, Any]:
    return {
        "id": row.id,
        "workspace_id": row.workspace_id,
        "flag_key": row.flag_key,
        "enabled": row.enabled,
        "rollout_percentage": row.rollout_percentage,
        "description": row.description,
        "updated_by": row.updated_by,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


async def upsert_feature_flag(
    db: AsyncSession,
    *,
    workspace_id: str,
    flag_key: str,
    enabled: bool,
    rollout_percentage: int,
    description: str | None,
    actor_id: str | None,
    actor_email: str,
) -> FeatureFlag:
    cleaned = normalize_flag_key(flag_key)
    pct = max(0, min(100, int(rollout_percentage)))
    row = (
        await db.execute(
            select(FeatureFlag).where(
                FeatureFlag.workspace_id == workspace_id,
                FeatureFlag.flag_key == cleaned,
            )
        )
    ).scalar_one_or_none()
    now = utcnow()
    if row is None:
        row = FeatureFlag(
            id=str(uuid4()),
            workspace_id=workspace_id,
            flag_key=cleaned,
            enabled=enabled,
            rollout_percentage=pct,
            description=description.strip() if description else None,
            updated_by=actor_id,
            created_at=now,
            updated_at=now,
        )
        db.add(row)
    else:
        row.enabled = enabled
        row.rollout_percentage = pct
        if description is not None:
            row.description = description.strip() or None
        row.updated_by = actor_id
        row.updated_at = now
    append_audit_log(
        db,
        workspace_id=workspace_id,
        action="feature_flag.updated",
        resource_type="feature_flag",
        resource_id=row.id,
        actor_id=actor_id,
        actor_email=actor_email,
        metadata={"flag_key": cleaned, "enabled": enabled, "rollout_percentage": pct},
    )
    await db.commit()
    await db.refresh(row)
    return row


def require_feature_flag(flag_key: str):
    """FastAPI dependency enforcing a runtime feature flag at the API layer."""
    cleaned = flag_key.strip().lower()

    async def _guard(
        db: AsyncSession = Depends(get_db),
        ctx: AuthContext = Depends(get_active_workspace),
    ) -> dict[str, Any]:
        row = (
            await db.execute(
                select(FeatureFlag).where(
                    FeatureFlag.workspace_id == ctx.workspace_id,
                    FeatureFlag.flag_key == cleaned,
                )
            )
        ).scalar_one_or_none()
        decision = evaluate_flag_row(
            row, workspace_id=ctx.workspace_id, flag_key=cleaned, subject_id=ctx.user.id
        )
        if not decision["active"]:
            raise HTTPException(
                status_code=403,
                detail=f"Feature flag '{cleaned}' is not enabled for this workspace subject",
            )
        return decision

    return _guard
