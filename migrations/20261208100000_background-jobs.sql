-- P3: DB-backed background job queue with retries, timeouts, and dead-letter queue (DLQ).
-- Rollback pair: migrations/rollback/20261208100000_background-jobs.down.sql

CREATE TABLE IF NOT EXISTS background_jobs (
    id UUID PRIMARY KEY,
    workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    job_type TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued',
    payload_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    result_json JSONB NULL,
    artifact_content BYTEA NULL,
    artifact_filename TEXT NULL,
    artifact_media_type TEXT NULL,
    attempt_count INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 3,
    timeout_seconds INTEGER NOT NULL DEFAULT 60,
    next_attempt_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    started_at TIMESTAMPTZ NULL,
    finished_at TIMESTAMPTZ NULL,
    last_error TEXT NULL,
    created_by UUID NULL,
    created_by_email TEXT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_background_jobs_ws_created_desc
    ON background_jobs (workspace_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_background_jobs_claimable
    ON background_jobs (status, next_attempt_at ASC)
    WHERE status IN ('queued', 'failed');

CREATE INDEX IF NOT EXISTS idx_background_jobs_ws_status
    ON background_jobs (workspace_id, status);
