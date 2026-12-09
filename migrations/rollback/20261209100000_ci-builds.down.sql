-- rollback-for: 20261209100000_ci-builds.sql
-- Data-loss note: rolling back drops ci_builds, ci_build_log_chunks, ci_build_artifacts, and scan_runs.ci_build_id.
-- Export any required CI build audit history before running this rollback.
DROP INDEX IF EXISTS idx_scan_runs_ci_build;
ALTER TABLE scan_runs DROP COLUMN IF EXISTS ci_build_id;
DROP TABLE IF EXISTS ci_build_artifacts;
DROP TABLE IF EXISTS ci_build_log_chunks;
DROP TABLE IF EXISTS ci_builds;
