-- rollback-for: 20261208130000_scim-and-sso.sql
DROP INDEX IF EXISTS idx_scim_groups_ws_created;
DROP TABLE IF EXISTS scim_groups;
DROP INDEX IF EXISTS idx_scim_users_ws_active;
DROP TABLE IF EXISTS scim_users;
DROP INDEX IF EXISTS idx_scim_tokens_ws_created;
DROP TABLE IF EXISTS scim_tokens;
ALTER TABLE workspace_settings DROP COLUMN IF EXISTS sso_provider;
ALTER TABLE workspace_settings DROP COLUMN IF EXISTS sso_enforced;
