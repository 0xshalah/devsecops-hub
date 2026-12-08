-- I4: Scoped service accounts with rotation/expiry and dual-control break-glass owner elevation grants.
-- Rollback pair: migrations/rollback/20261208140000_service-accounts-break-glass.down.sql

CREATE TABLE IF NOT EXISTS service_accounts (
    id UUID PRIMARY KEY,
    workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    description TEXT NULL,
    scopes_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    token_prefix TEXT NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    expires_at TIMESTAMPTZ NOT NULL,
    revoked_at TIMESTAMPTZ NULL,
    last_used_at TIMESTAMPTZ NULL,
    rotated_at TIMESTAMPTZ NULL,
    created_by UUID NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_service_accounts_ws_created
    ON service_accounts (workspace_id, created_at DESC);

CREATE TABLE IF NOT EXISTS break_glass_grants (
    id UUID PRIMARY KEY,
    workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    target_user_id UUID NOT NULL,
    target_user_email TEXT NULL,
    approval_id UUID NOT NULL,
    previous_role TEXT NOT NULL,
    reason TEXT NOT NULL,
    granted_by UUID NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    revoked_at TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_break_glass_ws_created
    ON break_glass_grants (workspace_id, created_at DESC);
