-- Targeted partial indexes identified by P2 EXPLAIN (ANALYZE, BUFFERS) audit on 100k-finding dataset.
-- All statements are idempotent (`IF NOT EXISTS`) and safe for repeated execution.

CREATE INDEX IF NOT EXISTS idx_findings_ws_active_risk_id
    ON public.findings (workspace_id, risk_score DESC, id DESC)
    WHERE deleted_at IS NULL;

CREATE INDEX IF NOT EXISTS idx_findings_ws_resolved_mttr
    ON public.findings (workspace_id, resolved_at DESC)
    WHERE triage_status = 'resolved' AND resolved_at IS NOT NULL AND deleted_at IS NULL;

CREATE INDEX IF NOT EXISTS idx_scan_runs_ws_active_started_desc
    ON public.scan_runs (workspace_id, started_at DESC)
    WHERE deleted_at IS NULL;

CREATE INDEX IF NOT EXISTS idx_sbom_documents_ws_active_created_desc
    ON public.sbom_documents (workspace_id, created_at DESC)
    WHERE deleted_at IS NULL;
