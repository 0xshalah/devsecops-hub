-- Platform controls: legal hold and workspace entitlements.
-- Idempotent so local databases and repeated deploys are safe.

CREATE TABLE IF NOT EXISTS legal_holds (
    id uuid PRIMARY KEY,
    workspace_id uuid NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    resource_type text NOT NULL,
    resource_id text,
    reason text NOT NULL,
    created_by uuid,
    created_by_email text,
    created_at timestamptz NOT NULL DEFAULT now(),
    released_by uuid,
    released_by_email text,
    released_at timestamptz,
    release_reason text
);

CREATE INDEX IF NOT EXISTS idx_legal_holds_ws_active
    ON legal_holds (workspace_id, released_at);
CREATE INDEX IF NOT EXISTS idx_legal_holds_target
    ON legal_holds (workspace_id, resource_type, resource_id);

CREATE TABLE IF NOT EXISTS workspace_entitlements (
    workspace_id uuid PRIMARY KEY REFERENCES workspaces(id) ON DELETE CASCADE,
    plan text NOT NULL DEFAULT 'team',
    max_services integer NOT NULL DEFAULT 25,
    max_findings integer NOT NULL DEFAULT 100000,
    max_storage_bytes bigint NOT NULL DEFAULT 5368709120,
    retention_days integer NOT NULL DEFAULT 90,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
