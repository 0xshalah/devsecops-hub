-- N2: Webhook delivery store with retries, DLQ, and replay auditability.

CREATE TABLE IF NOT EXISTS webhook_outbox_deliveries (
    id UUID PRIMARY KEY,
    workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    connector_id UUID NULL,
    direction TEXT NOT NULL DEFAULT 'outbound',
    provider TEXT NOT NULL,
    event_type TEXT NOT NULL,
    target_url TEXT NOT NULL,
    payload_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    status TEXT NOT NULL DEFAULT 'queued',
    attempt_count INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 3,
    last_status_code INTEGER NULL,
    last_error TEXT NULL,
    next_attempt_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    delivered_at TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_webhook_outbox_ws_status
    ON webhook_outbox_deliveries (workspace_id, status, next_attempt_at);

CREATE INDEX IF NOT EXISTS idx_webhook_outbox_ws_created
    ON webhook_outbox_deliveries (workspace_id, created_at);
