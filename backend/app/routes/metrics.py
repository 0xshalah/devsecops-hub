from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthContext
from app.core.database import get_db
from app.core.rbac import Permission, require_permission
from app.services.metrics_service import compute_overview_metrics_db

router = APIRouter(prefix="/api/v1", tags=["metrics"])


@router.get("/metrics/overview")
async def get_metrics_overview(
    window: Literal["30d", "90d", "180d"] = Query(default="30d"),
    service_id: str | None = Query(default=None, max_length=64),
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.METRICS_READ)),
) -> dict[str, Any]:
    return await compute_overview_metrics_db(
        db,
        workspace_id=ctx.workspace_id,
        window=window,
        service_id=service_id,
    )
