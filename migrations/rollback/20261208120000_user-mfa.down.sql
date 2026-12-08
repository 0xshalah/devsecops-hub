-- rollback-for: 20261208120000_user-mfa.sql
DROP INDEX IF EXISTS idx_user_mfa_ws_enabled;
DROP TABLE IF EXISTS user_mfa_factors;
