-- rollback-for: 20261208090000_query-plan-indexes.sql
--
-- Data-loss notes:
--   1. Index-only rollback: zero row data is modified or lost.
--   2. Dropping these partial indexes reverts findings, MTTR, scan_runs, and sbom_documents
--      list queries to the previous broader indexes (higher sort/heap-scan cost on 100k+ tenants).

DROP INDEX IF EXISTS public.idx_sbom_documents_ws_active_created_desc;
DROP INDEX IF EXISTS public.idx_scan_runs_ws_active_started_desc;
DROP INDEX IF EXISTS public.idx_findings_ws_resolved_mttr;
DROP INDEX IF EXISTS public.idx_findings_ws_active_risk_id;
