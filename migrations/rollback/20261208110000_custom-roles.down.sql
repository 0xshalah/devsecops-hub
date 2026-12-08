-- rollback-for: 20261208110000_custom-roles.sql
DROP INDEX IF EXISTS idx_custom_roles_ws_created_desc;
DROP TABLE IF EXISTS custom_roles;
