-- rollback-for: 20261208100000_background-jobs.sql
DROP INDEX IF EXISTS idx_background_jobs_ws_status;
DROP INDEX IF EXISTS idx_background_jobs_claimable;
DROP INDEX IF EXISTS idx_background_jobs_ws_created_desc;
DROP TABLE IF EXISTS background_jobs;
