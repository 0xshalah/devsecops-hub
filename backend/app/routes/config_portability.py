"""Workspace configuration export and import.

Secrets never leave the workspace. Connectors are exported as metadata and imported disabled with
an empty credential so an operator can re-enter the token; policies and safe settings are restored
directly.
"""

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthContext
from app.core.database import get_db
from app.core.rbac import Permission, require_permission
from app.models.domain import CIConnection, PolicyGate, WorkspaceSettings
from app.services.audit_service import append_audit_log
from app.services.connectors_service import create_connector
from app.services.settings_service import (
    get_or_create_workspace_settings,
    patch_workspace_settings,
    utcnow,
)

router = APIRouter(prefix="/api/v1/config", tags=["config"])

SETTINGS_FIELDS = (
    "default_sla_critical_days",
    "default_sla_high_days",
    "default_sla_medium_days",
    "default_sla_low_days",
    "kev_sla_override_days",
    "block_on_kev",
    "block_on_critical_count",
    "mode",
    "timezone",
    "raw_sarif_retention_days",
    "composite_risk_weights",
    "sla_targets_days",
    "max_risk_acceptance_days",
    "allow_private_connector_hosts",
    "notification_routing",
)


class ConfigImportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = 1
    settings: dict[str, Any] = Field(default_factory=dict)
    policies: list[dict[str, Any]] = Field(default_factory=list, max_length=200)
    connectors: list[dict[str, Any]] = Field(default_factory=list, max_length=100)


@router.get("/export")
async def export_config(
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.SETTINGS_READ)),
) -> dict[str, Any]:
    ws = await get_or_create_workspace_settings(db, ctx.workspace_id, commit=False)
    policies = (
        await db.execute(
            select(PolicyGate).where(
                PolicyGate.workspace_id == ctx.workspace_id,
                PolicyGate.deleted_at.is_(None),
            )
        )
    ).scalars().all()
    connectors = (
        await db.execute(
            select(CIConnection).where(
                CIConnection.workspace_id == ctx.workspace_id,
                CIConnection.deleted_at.is_(None),
            )
        )
    ).scalars().all()
    return {
        "version": 1,
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "workspace": {"name": ctx.workspace.name, "slug": ctx.workspace.slug},
        "settings": {
            field: getattr(ws, field)
            for field in SETTINGS_FIELDS
            if hasattr(ws, field)
        },
        "policies": [
            {
                "name": policy.name,
                "fail_closed": bool(policy.fail_closed),
                "rules_json": policy.rules_json or {},
                "enabled": bool(policy.enabled),
            }
            for policy in policies
        ],
        "connectors": [
            {
                "provider": row.provider,
                "name": row.display_name,
                "base_url": row.base_url,
                "environment": row.environment,
                "priority": row.priority,
                "is_default": bool(row.is_default),
                "timeout_seconds": row.timeout_seconds,
                "job_name": (row.config_json or {}).get("job_name"),
                "needs_credentials": True,
            }
            for row in connectors
        ],
    }


@router.post("/import")
async def import_config(
    req: ConfigImportRequest,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.SETTINGS_WRITE_SECURITY)),
) -> dict[str, Any]:
    if req.version != 1:
        return {"status": "unsupported_version", "imported": {}, "skipped": {}}

    settings_updates = {
        key: value for key, value in req.settings.items() if key in SETTINGS_FIELDS
    }
    settings_imported = 0
    if settings_updates:
        await patch_workspace_settings(
            db,
            workspace_id=ctx.workspace_id,
            updates=settings_updates,
            changed_fields=set(settings_updates),
            actor_id=ctx.user.id,
            actor_email=ctx.user.email,
        )
        settings_imported = len(settings_updates)

    existing_policy_names = {
        row[0]
        for row in (
            await db.execute(
                select(PolicyGate.name).where(
                    PolicyGate.workspace_id == ctx.workspace_id,
                    PolicyGate.deleted_at.is_(None),
                )
            )
        ).all()
    }
    policies_imported = 0
    policies_skipped = 0
    for item in req.policies:
        name = str(item.get("name") or "").strip()[:120]
        if not name:
            policies_skipped += 1
            continue
        if name.lower() in {n.lower() for n in existing_policy_names}:
            policies_skipped += 1
            continue
        now = utcnow()
        db.add(
            PolicyGate(
                workspace_id=ctx.workspace_id,
                name=name,
                decision="pass",
                fail_closed=bool(item.get("fail_closed", True)),
                rules_json=item.get("rules_json") or {},
                enabled=bool(item.get("enabled", True)),
                evaluated_at=now,
            )
        )
        existing_policy_names.add(name)
        policies_imported += 1

    existing_connector_names = {
        row[0]
        for row in (
            await db.execute(
                select(CIConnection.display_name).where(
                    CIConnection.workspace_id == ctx.workspace_id,
                    CIConnection.deleted_at.is_(None),
                )
            )
        ).all()
    }
    connectors_imported = 0
    connectors_skipped = 0
    for item in req.connectors:
        name = str(item.get("name") or "").strip()[:120]
        base_url = str(item.get("base_url") or "").strip()[:512]
        provider = str(item.get("provider") or "").strip()
        if not name or not base_url or not provider:
            connectors_skipped += 1
            continue
        if name in existing_connector_names:
            connectors_skipped += 1
            continue
        created = await create_connector(
            db,
            workspace_id=ctx.workspace_id,
            provider=provider,
            name=name,
            base_url=base_url,
            api_token="",
            actor_id=ctx.user.id,
            actor_email=ctx.user.email,
            environment=str(item.get("environment") or "cloud"),
            priority=int(item.get("priority") or 100),
            is_default=bool(item.get("is_default", False)),
            timeout_seconds=int(item.get("timeout_seconds") or 10),
        )
        if item.get("job_name"):
            row = await db.get(CIConnection, created["id"])
            if row is not None:
                row.config_json = {**(row.config_json or {}), "job_name": str(item["job_name"])[:200]}
        existing_connector_names.add(name)
        connectors_imported += 1

    append_audit_log(
        db,
        workspace_id=ctx.workspace_id,
        action="workspace.config_imported",
        resource_type="workspace_config",
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        metadata={
            "settings": settings_imported,
            "policies": policies_imported,
            "connectors": connectors_imported,
        },
    )
    await db.commit()
    return {
        "status": "imported",
        "imported": {
            "settings": settings_imported,
            "policies": policies_imported,
            "connectors": connectors_imported,
        },
        "skipped": {
            "policies": policies_skipped,
            "connectors": connectors_skipped,
        },
        "note": "Connectors need API tokens before they become healthy.",
    }
