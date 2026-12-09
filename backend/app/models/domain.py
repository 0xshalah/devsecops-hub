from datetime import date, datetime, timezone
from uuid import uuid4

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    FetchedValue,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    LargeBinary,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

JSONBType = JSON().with_variant(JSONB, "postgresql")
UUIDType = Uuid(as_uuid=False)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _uuid_str() -> str:
    return str(uuid4())


def build_scan_run_idempotency_key(
    ci_connection_id: str | None,
    external_run_id: str,
    git_sha: str | None,
    scanner_name: str,
) -> tuple[str, str, str, str]:
    return (
        (ci_connection_id or "").strip(),
        external_run_id.strip(),
        (git_sha or "").strip().lower(),
        scanner_name.strip().lower(),
    )


class Base(DeclarativeBase):
    pass


class SoftDeleteMixin:
    """Archive instead of destroying user content; purge is a separate, owner-only action."""

    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    deleted_by: Mapped[str | None] = mapped_column(UUIDType, nullable=True)
    delete_reason: Mapped[str | None] = mapped_column(Text, nullable=True)


class Workspace(SoftDeleteMixin, Base):
    __tablename__ = "workspaces"
    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=_uuid_str)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    slug: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    mode: Mapped[str] = mapped_column(Text, default="personal", nullable=False)
    created_by: Mapped[str | None] = mapped_column(UUIDType, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)


class WorkspaceMembership(Base):
    __tablename__ = "workspace_memberships"
    __table_args__ = (UniqueConstraint("workspace_id", "user_id", name="uq_workspace_user"),)
    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(UUIDType, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(UUIDType, nullable=False, index=True)
    role: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)


class AccountDeletionRequest(Base):
    __tablename__ = "account_deletion_requests"

    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=_uuid_str)
    user_id: Mapped[str] = mapped_column(UUIDType, nullable=False, unique=True, index=True)
    email: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    execute_after: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SavedView(SoftDeleteMixin, Base):
    __tablename__ = "saved_views"

    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(
        UUIDType, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[str | None] = mapped_column(UUIDType, nullable=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    scope: Mapped[str] = mapped_column(Text, nullable=False, default="findings")
    query: Mapped[dict] = mapped_column(JSONBType, nullable=False, default=dict)
    is_shared: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )


class EvidenceSchedule(Base):
    __tablename__ = "evidence_schedules"

    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(
        UUIDType, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    format: Mapped[str] = mapped_column(Text, nullable=False, default="markdown")
    window: Mapped[str] = mapped_column("window_range", Text, nullable=False, default="30d")
    service_id: Mapped[str | None] = mapped_column(UUIDType, nullable=True)
    cadence: Mapped[str] = mapped_column(Text, nullable=False, default="weekly")
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    next_run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_filename: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_sha256: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_content: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    created_by: Mapped[str | None] = mapped_column(UUIDType, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )


class AutomationRule(Base):
    __tablename__ = "automation_rules"

    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(
        UUIDType, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    rule_type: Mapped[str] = mapped_column(Text, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    config_json: Mapped[dict] = mapped_column(JSONBType, nullable=False, default=dict)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[str | None] = mapped_column(UUIDType, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )


class ApprovalRequest(Base):
    __tablename__ = "approval_requests"

    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(
        UUIDType, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    action: Mapped[str] = mapped_column(Text, nullable=False)
    resource_type: Mapped[str] = mapped_column(Text, nullable=False)
    resource_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    payload_json: Mapped[dict] = mapped_column(JSONBType, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="pending")
    requested_by: Mapped[str | None] = mapped_column(UUIDType, nullable=True)
    requested_by_email: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_by: Mapped[str | None] = mapped_column(UUIDType, nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )


class WorkspaceSettings(Base):
    __tablename__ = "workspace_settings"
    workspace_id: Mapped[str] = mapped_column(UUIDType, ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True)
    default_sla_critical_days: Mapped[int] = mapped_column(Integer, default=7, nullable=False)
    default_sla_high_days: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    default_sla_medium_days: Mapped[int] = mapped_column(Integer, default=90, nullable=False)
    default_sla_low_days: Mapped[int] = mapped_column(Integer, default=180, nullable=False)
    kev_sla_override_days: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    block_on_kev: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    block_on_critical_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    mode: Mapped[str] = mapped_column(Text, default="personal", nullable=False)
    timezone: Mapped[str] = mapped_column(Text, default="Asia/Jakarta", nullable=False)
    raw_sarif_retention_days: Mapped[int] = mapped_column(Integer, default=90, nullable=False)
    composite_risk_weights: Mapped[dict] = mapped_column(
        JSONBType, default=lambda: {"cvss": 0.35, "epss": 0.30, "kev": 0.25, "exposure": 0.15}, nullable=False
    )
    sla_targets_days: Mapped[dict] = mapped_column(
        JSONBType, default=lambda: {"kev": 7, "P0_CRITICAL": 7, "P1_HIGH": 14, "P2_MEDIUM": 30, "P3_LOW": 90}, nullable=False
    )
    max_risk_acceptance_days: Mapped[int] = mapped_column(Integer, default=90, nullable=False)
    allow_private_connector_hosts: Mapped[list] = mapped_column(JSONBType, default=list, nullable=False)
    notification_routing: Mapped[dict] = mapped_column(
        JSONBType, default=lambda: {"on_gate_fail": True, "on_kev": True, "on_p1_high": False}, nullable=False
    )
    webhook_signing_secret_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    active_key_version: Mapped[str] = mapped_column(Text, default="v1", nullable=False)
    sso_enforced: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    sso_provider: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_by: Mapped[str | None] = mapped_column(UUIDType, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)


class CIConnection(SoftDeleteMixin, Base):
    __tablename__ = "ci_connections"
    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(UUIDType, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    provider: Mapped[str] = mapped_column(Text, nullable=False)
    display_name: Mapped[str] = mapped_column(Text, nullable=False)
    base_url: Mapped[str] = mapped_column(Text, nullable=False)
    credentials_ciphertext: Mapped[str] = mapped_column(Text, nullable=False)
    webhook_secret_ciphertext: Mapped[str | None] = mapped_column(Text, nullable=True)
    previous_webhook_secret_ciphertext: Mapped[str | None] = mapped_column(Text, nullable=True)
    webhook_secret_grace_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    config_json: Mapped[dict] = mapped_column(JSONBType, default=dict, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    environment: Mapped[str] = mapped_column(Text, default="cloud", nullable=False)
    priority: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    timeout_seconds: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    last_health_status: Mapped[str] = mapped_column(Text, default="unknown", nullable=False)
    last_health_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_webhook_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error_sanitized: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_sync_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)


class ServiceCITarget(Base):
    """Which Jenkins target and job a service should use, before workspace defaults."""

    __tablename__ = "service_ci_targets"
    __table_args__ = (
        UniqueConstraint("workspace_id", "service_id", "connector_id", name="uq_service_ci_target"),
        Index("idx_service_ci_targets_lookup", "workspace_id", "service_id", "priority"),
    )

    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(
        UUIDType, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    service_id: Mapped[str] = mapped_column(
        UUIDType, ForeignKey("services.id", ondelete="CASCADE"), nullable=False
    )
    connector_id: Mapped[str] = mapped_column(
        UUIDType, ForeignKey("ci_connections.id", ondelete="CASCADE"), nullable=False
    )
    job_name: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )


class CIBuildTrigger(Base):
    """One resolved trigger request and every target it tried, newest first in the UI."""

    __tablename__ = "ci_build_triggers"
    __table_args__ = (
        Index("idx_ci_build_triggers_ws_created", "workspace_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(
        UUIDType, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    service_id: Mapped[str | None] = mapped_column(
        UUIDType, ForeignKey("services.id", ondelete="SET NULL"), nullable=True
    )
    connector_id: Mapped[str | None] = mapped_column(
        UUIDType, ForeignKey("ci_connections.id", ondelete="SET NULL"), nullable=True
    )
    job_name: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    queue_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    attempts_json: Mapped[list] = mapped_column(JSONBType, default=list, nullable=False)
    error_sanitized: Mapped[str | None] = mapped_column(Text, nullable=True)
    actor_id: Mapped[str | None] = mapped_column(UUIDType, nullable=True)
    actor_email: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class CIBuild(Base):
    """Tracked Jenkins build lifecycle: queue -> running -> stages/console/artifacts -> terminal result."""

    __tablename__ = "ci_builds"
    __table_args__ = (
        Index("idx_ci_builds_ws_created", "workspace_id", "created_at"),
        Index("idx_ci_builds_ws_job_num", "workspace_id", "job_name", "build_number"),
    )

    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(
        UUIDType, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    service_id: Mapped[str | None] = mapped_column(
        UUIDType, ForeignKey("services.id", ondelete="SET NULL"), nullable=True
    )
    connector_id: Mapped[str | None] = mapped_column(
        UUIDType, ForeignKey("ci_connections.id", ondelete="SET NULL"), nullable=True
    )
    trigger_id: Mapped[str | None] = mapped_column(
        UUIDType, ForeignKey("ci_build_triggers.id", ondelete="SET NULL"), nullable=True
    )
    job_name: Mapped[str] = mapped_column(Text, nullable=False)
    branch: Mapped[str | None] = mapped_column(Text, nullable=True)
    commit_sha: Mapped[str | None] = mapped_column(Text, nullable=True)
    queue_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    queue_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    queue_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    build_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    build_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(Text, default="queued", nullable=False)
    result: Mapped[str | None] = mapped_column(Text, nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    estimated_duration_ms: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    queue_duration_ms: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    stage_json: Mapped[list] = mapped_column(JSONBType, default=list, nullable=False)
    stage_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    wfapi_available: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    log_bytes: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    log_truncated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_polled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error_sanitized: Mapped[str | None] = mapped_column(Text, nullable=True)
    consecutive_errors: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    lease_owner: Mapped[str | None] = mapped_column(Text, nullable=True)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[str | None] = mapped_column(UUIDType, nullable=True)
    triggered_by_email: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )


class CIBuildLogChunk(Base):
    """Progressive redacted Jenkins console log chunk."""

    __tablename__ = "ci_build_log_chunks"
    __table_args__ = (
        UniqueConstraint("build_id", "seq", name="uq_ci_build_log_chunks_build_seq"),
        Index("idx_ci_build_log_chunks_build_offset", "build_id", "start_offset"),
    )

    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(
        UUIDType, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    build_id: Mapped[str] = mapped_column(
        UUIDType, ForeignKey("ci_builds.id", ondelete="CASCADE"), nullable=False
    )
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    start_offset: Mapped[int] = mapped_column(BigInteger, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class CIBuildArtifact(Base):
    """Archived Jenkins build artifact metadata; downloads stream through backend."""

    __tablename__ = "ci_build_artifacts"
    __table_args__ = (
        UniqueConstraint("build_id", "relative_path", name="uq_ci_build_artifacts_build_path"),
    )

    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(
        UUIDType, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    build_id: Mapped[str] = mapped_column(
        UUIDType, ForeignKey("ci_builds.id", ondelete="CASCADE"), nullable=False
    )
    file_name: Mapped[str] = mapped_column(Text, nullable=False)
    relative_path: Mapped[str] = mapped_column(Text, nullable=False)
    size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    content_type: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class Service(SoftDeleteMixin, Base):
    __tablename__ = "services"
    __table_args__ = (
        Index(
            "uq_service_workspace_name_active",
            "workspace_id",
            "name",
            unique=True,
            sqlite_where=text("deleted_at IS NULL"),
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )
    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(UUIDType, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    repo_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    owner_team: Mapped[str | None] = mapped_column(Text, nullable=True)
    default_branch: Mapped[str] = mapped_column(Text, default="main", nullable=False)
    exposure: Mapped[str] = mapped_column(Text, default="internal_prod", nullable=False)
    criticality: Mapped[str] = mapped_column(Text, default="medium", nullable=False)
    ci_connection_id: Mapped[str | None] = mapped_column(UUIDType, ForeignKey("ci_connections.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)


class ScanRun(SoftDeleteMixin, Base):
    __tablename__ = "scan_runs"
    __table_args__ = (
        Index("idx_scan_runs_ws_created_desc", "workspace_id", "created_at"),
    )
    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(UUIDType, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    service_id: Mapped[str] = mapped_column(UUIDType, ForeignKey("services.id", ondelete="CASCADE"), nullable=False, index=True)
    ci_connection_id: Mapped[str | None] = mapped_column(UUIDType, ForeignKey("ci_connections.id", ondelete="SET NULL"), nullable=True)
    ci_build_id: Mapped[str | None] = mapped_column(UUIDType, ForeignKey("ci_builds.id", ondelete="SET NULL"), nullable=True, index=True)
    provider: Mapped[str] = mapped_column(Text, default="sarif", nullable=False)
    external_run_id: Mapped[str] = mapped_column(Text, nullable=False)
    scanner_name: Mapped[str] = mapped_column(Text, default="sarif", nullable=False)
    trigger_source: Mapped[str] = mapped_column(Text, default="ci_webhook", nullable=False)
    branch: Mapped[str | None] = mapped_column(Text, default="main", nullable=True)
    commit_sha: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(Text, default="completed", nullable=False)
    gate_decision: Mapped[str | None] = mapped_column(Text, nullable=True)
    blocking_reasons: Mapped[list] = mapped_column(JSONBType, default=list, nullable=False)
    sarif_artifact_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    sbom_artifact_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    sarif_storage_bucket: Mapped[str | None] = mapped_column(Text, nullable=True)
    sarif_storage_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    sarif_sha256: Mapped[str | None] = mapped_column(Text, nullable=True)
    sarif_size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    sarif_archive_status: Mapped[str] = mapped_column(Text, default="pending", nullable=False)
    sarif_archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sarif_pruned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    findings_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)


class ThreatIntelCache(Base):
    __tablename__ = "threat_intel_cache"
    cve_id: Mapped[str] = mapped_column(Text, primary_key=True)
    epss_score: Mapped[float] = mapped_column(Numeric(6, 5), default=0.0, nullable=False)
    epss_percentile: Mapped[float | None] = mapped_column(Numeric(6, 5), nullable=True)
    in_kev: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    kev_date_added: Mapped[date | None] = mapped_column(Date, nullable=True)
    kev_due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)


class Finding(SoftDeleteMixin, Base):
    __tablename__ = "findings"
    __table_args__ = (
        UniqueConstraint("workspace_id", "service_id", "fingerprint", name="uq_findings_ws_service_fp"),
        Index("idx_findings_ws_risk_desc", "workspace_id", "risk_score"),
        Index("idx_findings_ws_status_first_seen", "workspace_id", "triage_status", "first_seen_at"),
    )
    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(UUIDType, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    service_id: Mapped[str] = mapped_column(UUIDType, ForeignKey("services.id", ondelete="CASCADE"), nullable=False, index=True)
    first_scan_run_id: Mapped[str | None] = mapped_column(UUIDType, ForeignKey("scan_runs.id", ondelete="SET NULL"), nullable=True)
    latest_scan_run_id: Mapped[str | None] = mapped_column(UUIDType, ForeignKey("scan_runs.id", ondelete="SET NULL"), nullable=True)
    fingerprint: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    scanner_name: Mapped[str] = mapped_column(Text, default="sarif", nullable=False)
    category: Mapped[str] = mapped_column(Text, default="sast", nullable=False)
    rule_id: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    file_path: Mapped[str] = mapped_column(Text, default="", nullable=False)
    start_line: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    snippet: Mapped[str] = mapped_column(Text, default="", nullable=False)
    remediation_hint: Mapped[str | None] = mapped_column(Text, nullable=True)
    severity: Mapped[str] = mapped_column(Text, default="low", nullable=False)
    cve_id: Mapped[str | None] = mapped_column(Text, nullable=True, index=True)
    cwe_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    owasp_category: Mapped[str | None] = mapped_column(Text, nullable=True)
    cvss_score: Mapped[float] = mapped_column(Numeric(4, 2), default=0.0, nullable=False)
    epss_score: Mapped[float] = mapped_column(Numeric(6, 5), default=0.0, nullable=False)
    in_kev: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    risk_score: Mapped[float] = mapped_column(Numeric(5, 2), default=0.0, nullable=False, index=True)
    risk_tier: Mapped[str] = mapped_column(Text, default="low", nullable=False)
    priority_band: Mapped[str] = mapped_column(Text, default="P3_LOW", nullable=False, index=True)
    triage_status: Mapped[str] = mapped_column(Text, default="open", nullable=False, index=True)
    triage_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    risk_accepted_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    assigned_to: Mapped[str | None] = mapped_column(UUIDType, nullable=True)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    sla_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)


class RiskScoreSnapshot(Base):
    __tablename__ = "risk_scores"
    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(UUIDType, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    service_id: Mapped[str | None] = mapped_column(UUIDType, ForeignKey("services.id", ondelete="CASCADE"), nullable=True)
    score: Mapped[float] = mapped_column(Numeric(5, 2), nullable=False)
    open_critical: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    open_high: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    open_medium: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    open_low: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    open_kev: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class PolicyGate(SoftDeleteMixin, Base):
    __tablename__ = "policy_gates"
    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(UUIDType, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    service_id: Mapped[str | None] = mapped_column(UUIDType, ForeignKey("services.id", ondelete="CASCADE"), nullable=True)
    scan_run_id: Mapped[str | None] = mapped_column(UUIDType, ForeignKey("scan_runs.id", ondelete="CASCADE"), nullable=True)
    name: Mapped[str | None] = mapped_column(Text, nullable=True)
    decision: Mapped[str] = mapped_column(Text, default="pass", nullable=False)
    blocking_findings_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reasons: Mapped[list] = mapped_column(JSONBType, default=list, nullable=False)
    fail_closed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    rules_json: Mapped[dict] = mapped_column(JSONBType, default=dict, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("idx_audit_logs_ws_created_desc", "workspace_id", "created_at"),
    )
    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(UUIDType, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    actor_id: Mapped[str | None] = mapped_column(UUIDType, nullable=True)
    actor_type: Mapped[str] = mapped_column(Text, default="human", nullable=False)
    actor_email: Mapped[str | None] = mapped_column(Text, nullable=True)
    action: Mapped[str] = mapped_column(Text, nullable=False)
    resource_type: Mapped[str] = mapped_column(Text, nullable=False)
    resource_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[dict] = mapped_column("metadata", JSONBType, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class SBOMDocument(SoftDeleteMixin, Base):
    __tablename__ = "sbom_documents"
    __table_args__ = (
        Index("idx_sbom_documents_ws_svc_created", "workspace_id", "service_id", "created_at"),
        Index("idx_sbom_documents_ws_digest", "workspace_id", "artifact_digest"),
    )
    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(UUIDType, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    service_id: Mapped[str] = mapped_column(UUIDType, ForeignKey("services.id", ondelete="CASCADE"), nullable=False, index=True)
    scan_run_id: Mapped[str | None] = mapped_column(UUIDType, ForeignKey("scan_runs.id", ondelete="SET NULL"), nullable=True)
    format: Mapped[str] = mapped_column(Text, nullable=False)
    spec_version: Mapped[str] = mapped_column(Text, default="", nullable=False)
    serial_number_or_namespace: Mapped[str] = mapped_column(Text, default="", nullable=False)
    tool_name: Mapped[str] = mapped_column(Text, default="", nullable=False)
    tool_version: Mapped[str] = mapped_column(Text, default="", nullable=False)
    artifact_digest: Mapped[str] = mapped_column(Text, default="", nullable=False)
    git_sha: Mapped[str] = mapped_column(Text, default="", nullable=False)
    component_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    storage_bucket: Mapped[str | None] = mapped_column(Text, nullable=True)
    storage_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    document_sha256: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class SBOMComponent(Base):
    __tablename__ = "sbom_components"
    __table_args__ = (
        Index("idx_sbom_components_ws_purl", "workspace_id", "purl"),
        Index("idx_sbom_components_ws_name_ver", "workspace_id", "name", "version"),
        Index("idx_sbom_components_ws_ecosystem", "workspace_id", "ecosystem"),
        Index("idx_sbom_components_doc_id", "sbom_document_id"),
    )
    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(UUIDType, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    sbom_document_id: Mapped[str] = mapped_column(UUIDType, ForeignKey("sbom_documents.id", ondelete="CASCADE"), nullable=False)
    service_id: Mapped[str] = mapped_column(UUIDType, ForeignKey("services.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[str] = mapped_column(Text, default="", nullable=False)
    purl: Mapped[str] = mapped_column(Text, default="", nullable=False)
    cpe: Mapped[str | None] = mapped_column(Text, nullable=True)
    ecosystem: Mapped[str] = mapped_column(Text, default="unknown", nullable=False)
    supplier: Mapped[str | None] = mapped_column(Text, nullable=True)
    license_expression: Mapped[str | None] = mapped_column(Text, nullable=True)
    sha256_hash: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_direct: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    dependency_refs: Mapped[list] = mapped_column(JSONBType, default=list, nullable=False)


class ArtifactAttestation(SoftDeleteMixin, Base):
    __tablename__ = "artifact_attestations"
    __table_args__ = (
        Index("idx_artifact_attestations_ws_svc_created", "workspace_id", "service_id", "created_at"),
        Index("idx_artifact_attestations_ws_digest", "workspace_id", "image_digest"),
    )
    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(UUIDType, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    service_id: Mapped[str] = mapped_column(UUIDType, ForeignKey("services.id", ondelete="CASCADE"), nullable=False, index=True)
    scan_run_id: Mapped[str | None] = mapped_column(UUIDType, ForeignKey("scan_runs.id", ondelete="SET NULL"), nullable=True)
    image_ref: Mapped[str] = mapped_column(Text, nullable=False)
    image_digest: Mapped[str] = mapped_column(Text, nullable=False)
    verification_status: Mapped[str] = mapped_column(Text, nullable=False)
    signature_type: Mapped[str] = mapped_column(Text, default="sigstore_bundle", nullable=False)
    bundle_media_type: Mapped[str | None] = mapped_column(Text, nullable=True)
    signer_identity: Mapped[str | None] = mapped_column(Text, nullable=True)
    oidc_issuer: Mapped[str | None] = mapped_column(Text, nullable=True)
    rekor_log_index: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    rekor_log_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    predicate_types: Mapped[list] = mapped_column(JSONBType, default=list, nullable=False)
    raw_verification_summary: Mapped[dict] = mapped_column(JSONBType, default=dict, nullable=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class MCPToken(Base):
    __tablename__ = "mcp_tokens"
    __table_args__ = (
        Index("idx_mcp_tokens_ws_revoked", "workspace_id", "revoked_at"),
        Index("idx_mcp_tokens_hash", "token_hash"),
    )
    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(UUIDType, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    created_by_user_id: Mapped[str | None] = mapped_column(UUIDType, nullable=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    token_prefix: Mapped[str] = mapped_column(Text, nullable=False)
    token_hash: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    scopes: Mapped[list] = mapped_column(JSONBType, default=lambda: ["mcp:read"], nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class NotificationChannel(SoftDeleteMixin, Base):
    __tablename__ = "notification_channels"
    __table_args__ = (
        Index("idx_notification_channels_ws_provider_enabled", "workspace_id", "provider", "is_enabled"),
    )
    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(UUIDType, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    provider: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    encrypted_config: Mapped[str] = mapped_column(Text, nullable=False)
    routing_rules: Mapped[dict] = mapped_column(
        JSONBType,
        default=lambda: {
            "on_policy_fail": True,
            "on_kev_detected": True,
            "on_sla_breach": False,
            "min_severity": "high",
            "cooldown_minutes": 15,
        },
        nullable=False,
    )
    last_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error_sanitized: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)


class WebhookDelivery(Base):
    __tablename__ = "webhook_deliveries"
    __table_args__ = (Index("idx_webhook_deliveries_expires_at", "expires_at"),)
    delivery_id: Mapped[str] = mapped_column(Text, primary_key=True)
    provider: Mapped[str] = mapped_column(Text, nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class LegalHold(Base):
    __tablename__ = "legal_holds"
    __table_args__ = (
        Index("idx_legal_holds_ws_active", "workspace_id", "released_at"),
        Index("idx_legal_holds_target", "workspace_id", "resource_type", "resource_id"),
    )

    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(
        UUIDType, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    resource_type: Mapped[str] = mapped_column(Text, nullable=False)
    resource_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    created_by: Mapped[str | None] = mapped_column(UUIDType, nullable=True)
    created_by_email: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    released_by: Mapped[str | None] = mapped_column(UUIDType, nullable=True)
    released_by_email: Mapped[str | None] = mapped_column(Text, nullable=True)
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    release_reason: Mapped[str | None] = mapped_column(Text, nullable=True)


class WorkspaceEntitlement(Base):
    __tablename__ = "workspace_entitlements"

    workspace_id: Mapped[str] = mapped_column(
        UUIDType, ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True
    )
    plan: Mapped[str] = mapped_column(Text, default="team", nullable=False)
    max_services: Mapped[int] = mapped_column(Integer, default=25, nullable=False)
    max_findings: Mapped[int] = mapped_column(Integer, default=100000, nullable=False)
    max_storage_bytes: Mapped[int] = mapped_column(BigInteger, default=5 * 1024**3, nullable=False)
    retention_days: Mapped[int] = mapped_column(Integer, default=90, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )


class BackgroundJob(Base):
    __tablename__ = "background_jobs"
    __table_args__ = (
        Index("idx_background_jobs_ws_created_desc", "workspace_id", "created_at"),
        Index("idx_background_jobs_ws_status", "workspace_id", "status"),
    )

    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(
        UUIDType, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    job_type: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, default="queued", nullable=False)
    payload_json: Mapped[dict] = mapped_column(JSONBType, default=dict, nullable=False)
    result_json: Mapped[dict | None] = mapped_column(JSONBType, nullable=True)
    artifact_content: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    artifact_filename: Mapped[str | None] = mapped_column(Text, nullable=True)
    artifact_media_type: Mapped[str | None] = mapped_column(Text, nullable=True)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    timeout_seconds: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str | None] = mapped_column(UUIDType, nullable=True)
    created_by_email: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )


class CustomRole(Base):
    __tablename__ = "custom_roles"
    __table_args__ = (
        UniqueConstraint("workspace_id", "slug", name="uq_custom_roles_ws_slug"),
        Index("idx_custom_roles_ws_created_desc", "workspace_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(
        UUIDType, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    slug: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    permissions_json: Mapped[list] = mapped_column(JSONBType, default=list, nullable=False)
    conditions_json: Mapped[dict] = mapped_column(JSONBType, default=dict, nullable=False)
    created_by: Mapped[str | None] = mapped_column(UUIDType, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )


class UserMFAFactor(Base):
    __tablename__ = "user_mfa_factors"
    __table_args__ = (
        UniqueConstraint("workspace_id", "user_id", name="uq_user_mfa_ws_user"),
        Index("idx_user_mfa_ws_enabled", "workspace_id", "enabled"),
    )

    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(
        UUIDType, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[str] = mapped_column(UUIDType, nullable=False, index=True)
    secret_ciphertext: Mapped[str] = mapped_column(Text, nullable=False)
    recovery_codes_hashes: Mapped[list] = mapped_column(JSONBType, default=list, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_used_step: Mapped[int | None] = mapped_column(Integer, nullable=True)
    enrolled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )


class SCIMToken(Base):
    __tablename__ = "scim_tokens"
    __table_args__ = (Index("idx_scim_tokens_ws_created", "workspace_id", "created_at"),)

    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(
        UUIDType, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    token_prefix: Mapped[str] = mapped_column(Text, nullable=False)
    token_hash: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[str | None] = mapped_column(UUIDType, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class SCIMUser(Base):
    __tablename__ = "scim_users"
    __table_args__ = (
        UniqueConstraint("workspace_id", "user_name", name="uq_scim_users_ws_username"),
        Index("idx_scim_users_ws_active", "workspace_id", "active"),
    )

    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(
        UUIDType, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[str] = mapped_column(UUIDType, nullable=False, index=True)
    external_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    user_name: Mapped[str] = mapped_column(Text, nullable=False)
    display_name: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str] = mapped_column(Text, default="developer", nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )


class SCIMGroup(Base):
    __tablename__ = "scim_groups"
    __table_args__ = (
        UniqueConstraint("workspace_id", "display_name", name="uq_scim_groups_ws_name"),
        Index("idx_scim_groups_ws_created", "workspace_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(
        UUIDType, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    external_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    display_name: Mapped[str] = mapped_column(Text, nullable=False)
    mapped_role: Mapped[str] = mapped_column(Text, default="developer", nullable=False)
    member_ids_json: Mapped[list] = mapped_column(JSONBType, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )


class ServiceAccount(Base):
    __tablename__ = "service_accounts"
    __table_args__ = (Index("idx_service_accounts_ws_created", "workspace_id", "created_at"),)

    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(
        UUIDType, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    scopes_json: Mapped[list] = mapped_column(JSONBType, default=list, nullable=False)
    token_prefix: Mapped[str] = mapped_column(Text, nullable=False)
    token_hash: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rotated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[str | None] = mapped_column(UUIDType, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class BreakGlassGrant(Base):
    __tablename__ = "break_glass_grants"
    __table_args__ = (Index("idx_break_glass_ws_created", "workspace_id", "created_at"),)

    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(
        UUIDType, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    target_user_id: Mapped[str] = mapped_column(UUIDType, nullable=False, index=True)
    target_user_email: Mapped[str | None] = mapped_column(Text, nullable=True)
    approval_id: Mapped[str] = mapped_column(UUIDType, nullable=False)
    previous_role: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    granted_by: Mapped[str | None] = mapped_column(UUIDType, nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class WebhookOutboxDelivery(Base):
    __tablename__ = "webhook_outbox_deliveries"
    __table_args__ = (
        Index("idx_webhook_outbox_ws_status", "workspace_id", "status", "next_attempt_at"),
        Index("idx_webhook_outbox_ws_created", "workspace_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(
        UUIDType, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    connector_id: Mapped[str | None] = mapped_column(UUIDType, nullable=True)
    direction: Mapped[str] = mapped_column(Text, default="outbound", nullable=False)
    provider: Mapped[str] = mapped_column(Text, nullable=False)
    event_type: Mapped[str] = mapped_column(Text, nullable=False)
    target_url: Mapped[str] = mapped_column(Text, nullable=False)
    payload_json: Mapped[dict] = mapped_column(JSONBType, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(Text, default="queued", nullable=False)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    last_status_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )


class DeploymentRecord(Base):
    __tablename__ = "deployment_records"
    __table_args__ = (Index("idx_deployment_records_ws_env_created", "workspace_id", "environment", "created_at"),)

    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(
        UUIDType, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    environment: Mapped[str] = mapped_column(Text, nullable=False)
    git_sha: Mapped[str] = mapped_column(Text, nullable=False)
    image_digest: Mapped[str | None] = mapped_column(Text, nullable=True)
    action: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, default="succeeded", nullable=False)
    smoke_passed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    duration_seconds: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    previous_deployment_id: Mapped[str | None] = mapped_column(UUIDType, nullable=True)
    actor_id: Mapped[str | None] = mapped_column(UUIDType, nullable=True)
    actor_email: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class FeatureFlag(Base):
    __tablename__ = "feature_flags"
    __table_args__ = (
        UniqueConstraint("workspace_id", "flag_key", name="uq_feature_flags_ws_key"),
        Index("idx_feature_flags_ws_key", "workspace_id", "flag_key"),
    )

    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(
        UUIDType, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    flag_key: Mapped[str] = mapped_column(Text, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    rollout_percentage: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_by: Mapped[str | None] = mapped_column(UUIDType, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )


class RealtimeEvent(Base):
    __tablename__ = "realtime_events"
    __table_args__ = (
        Index("idx_realtime_events_ws_seq", "workspace_id", "sequence"),
        Index("idx_realtime_events_expiry", "expires_at"),
    )

    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=_uuid_str)
    sequence: Mapped[int] = mapped_column(
        BigInteger, unique=True, nullable=False, server_default=FetchedValue()
    )
    workspace_id: Mapped[str] = mapped_column(
        UUIDType, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    event_type: Mapped[str] = mapped_column(Text, nullable=False)
    resource_type: Mapped[str] = mapped_column(Text, nullable=False)
    resource_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    payload: Mapped[dict] = mapped_column(JSONBType, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class RealtimeEventCursor(Base):
    __tablename__ = "realtime_event_cursors"
    __table_args__ = (
        UniqueConstraint("workspace_id", "user_id", name="uq_realtime_event_cursors_ws_user"),
        Index("idx_realtime_event_cursors_ws", "workspace_id"),
    )

    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=_uuid_str)
    workspace_id: Mapped[str] = mapped_column(
        UUIDType, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[str | None] = mapped_column(UUIDType, nullable=True)
    last_sequence: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )
