from typing import Literal

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthContext
from app.core.database import get_db
from app.core.rbac import Permission, require_permission
from app.services.evidence_service import export_evidence_report

router = APIRouter(prefix="/api/v1", tags=["evidence"])


class EvidenceExportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    format: Literal["markdown", "pdf"] = "markdown"
    window: str = Field(default="30d", min_length=2, max_length=16)
    service_id: str | None = Field(default=None, max_length=64)


def _build_response(content: bytes, filename: str, media_type: str, sha256: str) -> Response:
    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
            "X-Evidence-SHA256": sha256,
            "Access-Control-Expose-Headers": "Content-Disposition, X-Evidence-SHA256",
        },
    )


@router.get("/evidence/export")
async def export_evidence_get(
    format: Literal["markdown", "pdf"] = Query(default="markdown"),
    window: str = Query(default="30d", min_length=2, max_length=16),
    service_id: str | None = Query(default=None, max_length=64),
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.EVIDENCE_EXPORT)),
) -> Response:
    artifact = await export_evidence_report(
        db,
        workspace_id=ctx.workspace_id,
        fmt=format,
        window=window,
        service_id=service_id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
    )
    return _build_response(artifact.content, artifact.filename, artifact.media_type, artifact.sha256)


@router.post("/evidence/export")
async def export_evidence_post(
    req: EvidenceExportRequest,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.EVIDENCE_EXPORT)),
) -> Response:
    artifact = await export_evidence_report(
        db,
        workspace_id=ctx.workspace_id,
        fmt=req.format,
        window=req.window,
        service_id=req.service_id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
    )
    return _build_response(artifact.content, artifact.filename, artifact.media_type, artifact.sha256)
