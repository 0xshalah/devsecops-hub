-- R3: Deployment records table for staging deploy, production promote, and audited one-command rollback.

CREATE TABLE IF NOT EXISTS deployment_records (
    id UUID PRIMARY KEY,
    workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    environment TEXT NOT NULL,
    git_sha TEXT NOT NULL,
    image_digest TEXT NULL,
    action TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'succeeded',
    smoke_passed BOOLEAN NOT NULL DEFAULT FALSE,
    duration_seconds DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    previous_deployment_id UUID NULL,
    actor_id UUID NULL,
    actor_email TEXT NULL,
    notes TEXT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_deployment_records_ws_env_created
    ON deployment_records (workspace_id, environment, created_at DESC);
