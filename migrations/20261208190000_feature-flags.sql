-- R4: Workspace-scoped runtime feature flags with deterministic percentage canary rollout.

CREATE TABLE IF NOT EXISTS feature_flags (
    id UUID PRIMARY KEY,
    workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    flag_key TEXT NOT NULL,
    enabled BOOLEAN NOT NULL DEFAULT FALSE,
    rollout_percentage INTEGER NOT NULL DEFAULT 0,
    description TEXT NULL,
    updated_by UUID NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_feature_flags_ws_key UNIQUE (workspace_id, flag_key)
);

CREATE INDEX IF NOT EXISTS idx_feature_flags_ws_key
    ON feature_flags (workspace_id, flag_key);
