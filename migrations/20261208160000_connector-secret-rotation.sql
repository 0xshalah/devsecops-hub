-- N3: Connector webhook secret rotation with bounded grace window.

ALTER TABLE ci_connections
    ADD COLUMN IF NOT EXISTS previous_webhook_secret_ciphertext TEXT NULL;

ALTER TABLE ci_connections
    ADD COLUMN IF NOT EXISTS webhook_secret_grace_expires_at TIMESTAMPTZ NULL;
