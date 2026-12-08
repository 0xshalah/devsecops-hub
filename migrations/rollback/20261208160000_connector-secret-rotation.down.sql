-- rollback-for: 20261208160000_connector-secret-rotation.sql
ALTER TABLE ci_connections
    DROP COLUMN IF EXISTS webhook_secret_grace_expires_at;

ALTER TABLE ci_connections
    DROP COLUMN IF EXISTS previous_webhook_secret_ciphertext;
