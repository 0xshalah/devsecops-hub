-- Soft delete for user content. Rows are archived for 30 days, then purged by an explicit action.
-- Audit logs stay immutable; they are not part of this table list.

ALTER TABLE public.workspaces
    ADD COLUMN IF NOT EXISTS deleted_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS deleted_by UUID,
    ADD COLUMN IF NOT EXISTS delete_reason TEXT;
CREATE INDEX IF NOT EXISTS ix_workspaces_deleted_at ON public.workspaces (deleted_at);

ALTER TABLE public.ci_connections
    ADD COLUMN IF NOT EXISTS deleted_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS deleted_by UUID,
    ADD COLUMN IF NOT EXISTS delete_reason TEXT;
CREATE INDEX IF NOT EXISTS ix_ci_connections_deleted_at ON public.ci_connections (deleted_at);

ALTER TABLE public.services
    ADD COLUMN IF NOT EXISTS deleted_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS deleted_by UUID,
    ADD COLUMN IF NOT EXISTS delete_reason TEXT;
CREATE INDEX IF NOT EXISTS ix_services_deleted_at ON public.services (deleted_at);
ALTER TABLE public.services DROP CONSTRAINT IF EXISTS uq_service_workspace_name;
CREATE UNIQUE INDEX IF NOT EXISTS uq_service_workspace_name_active
    ON public.services (workspace_id, name) WHERE deleted_at IS NULL;

ALTER TABLE public.scan_runs
    ADD COLUMN IF NOT EXISTS deleted_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS deleted_by UUID,
    ADD COLUMN IF NOT EXISTS delete_reason TEXT;
CREATE INDEX IF NOT EXISTS ix_scan_runs_deleted_at ON public.scan_runs (deleted_at);

ALTER TABLE public.findings
    ADD COLUMN IF NOT EXISTS deleted_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS deleted_by UUID,
    ADD COLUMN IF NOT EXISTS delete_reason TEXT;
CREATE INDEX IF NOT EXISTS ix_findings_deleted_at ON public.findings (deleted_at);

ALTER TABLE public.policy_gates
    ADD COLUMN IF NOT EXISTS deleted_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS deleted_by UUID,
    ADD COLUMN IF NOT EXISTS delete_reason TEXT;
CREATE INDEX IF NOT EXISTS ix_policy_gates_deleted_at ON public.policy_gates (deleted_at);

ALTER TABLE public.sbom_documents
    ADD COLUMN IF NOT EXISTS deleted_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS deleted_by UUID,
    ADD COLUMN IF NOT EXISTS delete_reason TEXT;
CREATE INDEX IF NOT EXISTS ix_sbom_documents_deleted_at ON public.sbom_documents (deleted_at);

ALTER TABLE public.artifact_attestations
    ADD COLUMN IF NOT EXISTS deleted_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS deleted_by UUID,
    ADD COLUMN IF NOT EXISTS delete_reason TEXT;
CREATE INDEX IF NOT EXISTS ix_artifact_attestations_deleted_at ON public.artifact_attestations (deleted_at);

ALTER TABLE public.notification_channels
    ADD COLUMN IF NOT EXISTS deleted_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS deleted_by UUID,
    ADD COLUMN IF NOT EXISTS delete_reason TEXT;
CREATE INDEX IF NOT EXISTS ix_notification_channels_deleted_at ON public.notification_channels (deleted_at);

ALTER TABLE public.saved_views
    ADD COLUMN IF NOT EXISTS deleted_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS deleted_by UUID,
    ADD COLUMN IF NOT EXISTS delete_reason TEXT;
CREATE INDEX IF NOT EXISTS ix_saved_views_deleted_at ON public.saved_views (deleted_at);
