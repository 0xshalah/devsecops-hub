-- rollback-for: 20261208140000_service-accounts-break-glass.sql
DROP INDEX IF EXISTS idx_break_glass_ws_created;
DROP TABLE IF EXISTS break_glass_grants;
DROP INDEX IF EXISTS idx_service_accounts_ws_created;
DROP TABLE IF EXISTS service_accounts;
