-- I2: Per-workspace user TOTP MFA factors with encrypted secrets and hashed one-time recovery codes.
-- Rollback pair: migrations/rollback/20261208120000_user-mfa.down.sql

CREATE TABLE IF NOT EXISTS user_mfa_factors (
    id UUID PRIMARY KEY,
    workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    user_id UUID NOT NULL,
    secret_ciphertext TEXT NOT NULL,
    recovery_codes_hashes JSONB NOT NULL DEFAULT '[]'::jsonb,
    enabled BOOLEAN NOT NULL DEFAULT FALSE,
    last_used_step INTEGER NULL,
    enrolled_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    verified_at TIMESTAMPTZ NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_user_mfa_ws_user UNIQUE (workspace_id, user_id)
);

CREATE INDEX IF NOT EXISTS idx_user_mfa_ws_enabled
    ON user_mfa_factors (workspace_id, enabled);
