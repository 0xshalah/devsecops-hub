-- Full Jenkins Build Experience in Dashboard: ci_builds, ci_build_log_chunks, ci_build_artifacts, and scan_runs.ci_build_id linkage.

CREATE TABLE IF NOT EXISTS ci_builds (
    id UUID PRIMARY KEY,
    workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    service_id UUID NULL REFERENCES services(id) ON DELETE SET NULL,
    connector_id UUID NULL REFERENCES ci_connections(id) ON DELETE SET NULL,
    trigger_id UUID NULL REFERENCES ci_build_triggers(id) ON DELETE SET NULL,
    job_name TEXT NOT NULL,
    branch TEXT NULL,
    commit_sha TEXT NULL,
    queue_id TEXT NULL,
    queue_url TEXT NULL,
    queue_reason TEXT NULL,
    build_number INTEGER NULL,
    build_url TEXT NULL,
    status TEXT NOT NULL DEFAULT 'queued',
    result TEXT NULL,
    duration_ms BIGINT NULL,
    estimated_duration_ms BIGINT NULL,
    queue_duration_ms BIGINT NULL,
    started_at TIMESTAMPTZ NULL,
    completed_at TIMESTAMPTZ NULL,
    stage_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    stage_updated_at TIMESTAMPTZ NULL,
    wfapi_available BOOLEAN NULL,
    log_bytes BIGINT NOT NULL DEFAULT 0,
    log_truncated BOOLEAN NOT NULL DEFAULT FALSE,
    last_polled_at TIMESTAMPTZ NULL,
    last_error_sanitized TEXT NULL,
    consecutive_errors INTEGER NOT NULL DEFAULT 0,
    lease_owner TEXT NULL,
    lease_until TIMESTAMPTZ NULL,
    created_by UUID NULL,
    triggered_by_email TEXT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_ci_builds_ws_created
    ON ci_builds (workspace_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_ci_builds_active
    ON ci_builds (status) WHERE status IN ('queued', 'running');

CREATE INDEX IF NOT EXISTS idx_ci_builds_ws_job_num
    ON ci_builds (workspace_id, job_name, build_number);

CREATE TABLE IF NOT EXISTS ci_build_log_chunks (
    id UUID PRIMARY KEY,
    build_id UUID NOT NULL REFERENCES ci_builds(id) ON DELETE CASCADE,
    seq INTEGER NOT NULL,
    start_offset BIGINT NOT NULL,
    content TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_ci_build_log_chunks_build_seq UNIQUE (build_id, seq)
);

CREATE INDEX IF NOT EXISTS idx_ci_build_log_chunks_build_offset
    ON ci_build_log_chunks (build_id, start_offset);

CREATE TABLE IF NOT EXISTS ci_build_artifacts (
    id UUID PRIMARY KEY,
    build_id UUID NOT NULL REFERENCES ci_builds(id) ON DELETE CASCADE,
    file_name TEXT NOT NULL,
    relative_path TEXT NOT NULL,
    size_bytes BIGINT NULL,
    content_type TEXT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_ci_build_artifacts_build_path UNIQUE (build_id, relative_path)
);

ALTER TABLE scan_runs
    ADD COLUMN IF NOT EXISTS ci_build_id UUID NULL REFERENCES ci_builds(id) ON DELETE SET NULL;

CREATE INDEX IF NOT EXISTS idx_scan_runs_ci_build
    ON scan_runs (ci_build_id);

ALTER TABLE public.ci_builds ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ci_build_log_chunks ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ci_build_artifacts ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS ci_builds_member_select ON public.ci_builds;
CREATE POLICY ci_builds_member_select ON public.ci_builds
    FOR SELECT USING (public.is_workspace_member(workspace_id));

DROP POLICY IF EXISTS ci_build_log_chunks_member_select ON public.ci_build_log_chunks;
CREATE POLICY ci_build_log_chunks_member_select ON public.ci_build_log_chunks
    FOR SELECT USING (
        EXISTS (
            SELECT 1 FROM public.ci_builds b
            WHERE b.id = build_id AND public.is_workspace_member(b.workspace_id)
        )
    );

DROP POLICY IF EXISTS ci_build_artifacts_member_select ON public.ci_build_artifacts;
CREATE POLICY ci_build_artifacts_member_select ON public.ci_build_artifacts
    FOR SELECT USING (
        EXISTS (
            SELECT 1 FROM public.ci_builds b
            WHERE b.id = build_id AND public.is_workspace_member(b.workspace_id)
        )
    );
