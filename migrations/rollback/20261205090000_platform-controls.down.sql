-- rollback-for: 20261205090000_platform-controls.sql
--
-- Data-loss notes:
--   1. Dropping `workspace_entitlements` removes custom plan limits and retention overrides;
--      export `SELECT * FROM workspace_entitlements` before executing in production.
--   2. Dropping `legal_holds` destroys active legal holds that guard records against purge;
--      NEVER run this rollback while any unreleased legal hold (`released_at IS NULL`) exists.
--   3. Safe to re-run because all statements use `IF EXISTS`.

DROP TABLE IF EXISTS workspace_entitlements;
DROP INDEX IF EXISTS idx_legal_holds_target;
DROP INDEX IF EXISTS idx_legal_holds_ws_active;
DROP TABLE IF EXISTS legal_holds;
