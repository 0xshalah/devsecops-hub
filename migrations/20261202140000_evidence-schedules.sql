-- Scheduled evidence reports. Each schedule keeps only its latest generated artifact.
CREATE TABLE IF NOT EXISTS evidence_schedules (
    id UUID PRIMARY KEY,
    workspace_id UUID NOT NULL REFERENCES workspaces (id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    format TEXT NOT NULL DEFAULT 'markdown',
    window_range TEXT NOT NULL DEFAULT '30d',
    service_id UUID,
    cadence TEXT NOT NULL DEFAULT 'weekly',
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    next_run_at TIMESTAMPTZ NOT NULL,
    last_run_at TIMESTAMPTZ,
    last_filename TEXT,
    last_sha256 TEXT,
    last_content BYTEA,
    created_by UUID,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_evidence_schedules_workspace_next
    ON evidence_schedules (workspace_id, next_run_at);
