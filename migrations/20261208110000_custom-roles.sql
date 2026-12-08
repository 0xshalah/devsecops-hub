-- I1: Workspace-scoped custom roles / ABAC with explicit permission sets (owner-only ceiling enforced in app).
-- Rollback pair: migrations/rollback/20261208110000_custom-roles.down.sql

CREATE TABLE IF NOT EXISTS custom_roles (
    id UUID PRIMARY KEY,
    workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    slug TEXT NOT NULL,
    name TEXT NOT NULL,
    description TEXT NULL,
    permissions_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    conditions_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_by UUID NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_custom_roles_ws_slug UNIQUE (workspace_id, slug)
);

CREATE INDEX IF NOT EXISTS idx_custom_roles_ws_created_desc
    ON custom_roles (workspace_id, created_at DESC);
