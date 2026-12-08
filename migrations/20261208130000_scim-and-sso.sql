-- I3: SCIM 2.0 user/group provisioning tables and per-workspace SSO enforcement flags.
-- Rollback pair: migrations/rollback/20261208130000_scim-and-sso.down.sql

ALTER TABLE workspace_settings
    ADD COLUMN IF NOT EXISTS sso_enforced BOOLEAN NOT NULL DEFAULT FALSE;

ALTER TABLE workspace_settings
    ADD COLUMN IF NOT EXISTS sso_provider TEXT NULL;

CREATE TABLE IF NOT EXISTS scim_tokens (
    id UUID PRIMARY KEY,
    workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    token_prefix TEXT NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    revoked_at TIMESTAMPTZ NULL,
    last_used_at TIMESTAMPTZ NULL,
    created_by UUID NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_scim_tokens_ws_created
    ON scim_tokens (workspace_id, created_at DESC);

CREATE TABLE IF NOT EXISTS scim_users (
    id UUID PRIMARY KEY,
    workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    user_id UUID NOT NULL,
    external_id TEXT NULL,
    user_name TEXT NOT NULL,
    display_name TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'developer',
    active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_scim_users_ws_username UNIQUE (workspace_id, user_name)
);

CREATE INDEX IF NOT EXISTS idx_scim_users_ws_active
    ON scim_users (workspace_id, active);

CREATE TABLE IF NOT EXISTS scim_groups (
    id UUID PRIMARY KEY,
    workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    external_id TEXT NULL,
    display_name TEXT NOT NULL,
    mapped_role TEXT NOT NULL DEFAULT 'developer',
    member_ids_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_scim_groups_ws_name UNIQUE (workspace_id, display_name)
);

CREATE INDEX IF NOT EXISTS idx_scim_groups_ws_created
    ON scim_groups (workspace_id, created_at DESC);
