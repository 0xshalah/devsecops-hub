-- Batch 2 Schema Parity & Performance Indexes for Live InsForge PostgreSQL
-- Aligns live tables with FastAPI Control Plane ORM contracts (UUID, TIMESTAMPTZ, JSONB).

-- 1. workspaces: mode column (personal | team)
ALTER TABLE public.workspaces
  ADD COLUMN IF NOT EXISTS mode TEXT NOT NULL DEFAULT 'personal';

-- 2. workspace_settings: full governance, RBVM weights, SLA targets, SSRF allowlist & encrypted webhook secret
ALTER TABLE public.workspace_settings
  ADD COLUMN IF NOT EXISTS mode TEXT NOT NULL DEFAULT 'personal',
  ADD COLUMN IF NOT EXISTS timezone TEXT NOT NULL DEFAULT 'Asia/Jakarta',
  ADD COLUMN IF NOT EXISTS raw_sarif_retention_days INTEGER NOT NULL DEFAULT 90,
  ADD COLUMN IF NOT EXISTS composite_risk_weights JSONB NOT NULL DEFAULT '{"cvss": 0.35, "epss": 0.30, "kev": 0.25, "exposure": 0.15}'::jsonb,
  ADD COLUMN IF NOT EXISTS sla_targets_days JSONB NOT NULL DEFAULT '{"kev": 7, "P0_CRITICAL": 7, "P1_HIGH": 14, "P2_MEDIUM": 30, "P3_LOW": 90}'::jsonb,
  ADD COLUMN IF NOT EXISTS max_risk_acceptance_days INTEGER NOT NULL DEFAULT 90,
  ADD COLUMN IF NOT EXISTS allow_private_connector_hosts JSONB NOT NULL DEFAULT '[]'::jsonb,
  ADD COLUMN IF NOT EXISTS notification_routing JSONB NOT NULL DEFAULT '{"on_gate_fail": true, "on_kev": true, "on_p1_high": false}'::jsonb,
  ADD COLUMN IF NOT EXISTS webhook_signing_secret_encrypted TEXT,
  ADD COLUMN IF NOT EXISTS active_key_version TEXT NOT NULL DEFAULT 'v1';

-- 3. ci_connections: health/sync/webhook telemetry, atomic cooldown column, and provider check
ALTER TABLE public.ci_connections
  ADD COLUMN IF NOT EXISTS config_json JSONB NOT NULL DEFAULT '{}'::jsonb,
  ADD COLUMN IF NOT EXISTS last_webhook_at TIMESTAMPTZ,
  ADD COLUMN IF NOT EXISTS last_error_sanitized TEXT,
  ADD COLUMN IF NOT EXISTS last_sync_requested_at TIMESTAMPTZ;

ALTER TABLE public.ci_connections DROP CONSTRAINT IF EXISTS ci_connections_provider_check;
ALTER TABLE public.ci_connections
  ADD CONSTRAINT ci_connections_provider_check
  CHECK (provider IN ('github', 'gitlab', 'jenkins', 'sonarqube', 'snyk', 'trivy', 'sarif'));

-- 4. services: default_branch, ci_connection_id, and canonical exposure values
ALTER TABLE public.services
  ADD COLUMN IF NOT EXISTS default_branch TEXT NOT NULL DEFAULT 'main',
  ADD COLUMN IF NOT EXISTS ci_connection_id UUID REFERENCES public.ci_connections(id) ON DELETE SET NULL;

ALTER TABLE public.services DROP CONSTRAINT IF EXISTS services_exposure_check;
ALTER TABLE public.services
  ADD CONSTRAINT services_exposure_check
  CHECK (exposure IN ('internet_facing', 'internal', 'isolated', 'internet_facing_prod', 'internal_prod', 'staging', 'dev'));

-- 5. scan_runs: ci_connection_id, trigger_source, gate_decision, blocking_reasons, and 4-tuple idempotency
ALTER TABLE public.scan_runs
  ADD COLUMN IF NOT EXISTS ci_connection_id UUID REFERENCES public.ci_connections(id) ON DELETE SET NULL,
  ADD COLUMN IF NOT EXISTS trigger_source TEXT NOT NULL DEFAULT 'ci_webhook',
  ADD COLUMN IF NOT EXISTS gate_decision TEXT,
  ADD COLUMN IF NOT EXISTS blocking_reasons JSONB NOT NULL DEFAULT '[]'::jsonb;

CREATE UNIQUE INDEX IF NOT EXISTS uq_scan_runs_4tuple_idempotency
  ON public.scan_runs (
    workspace_id,
    COALESCE(ci_connection_id, '00000000-0000-0000-0000-000000000000'::uuid),
    external_run_id,
    COALESCE(commit_sha, ''),
    scanner_name
  );

-- 6. findings: canonical RBVM/triage fields + composite fingerprint uniqueness per (workspace_id, service_id, fingerprint)
ALTER TABLE public.findings
  ADD COLUMN IF NOT EXISTS first_scan_run_id UUID REFERENCES public.scan_runs(id) ON DELETE SET NULL,
  ADD COLUMN IF NOT EXISTS scanner_name TEXT NOT NULL DEFAULT 'sarif',
  ADD COLUMN IF NOT EXISTS category TEXT NOT NULL DEFAULT 'sast',
  ADD COLUMN IF NOT EXISTS snippet TEXT NOT NULL DEFAULT '',
  ADD COLUMN IF NOT EXISTS remediation_hint TEXT,
  ADD COLUMN IF NOT EXISTS priority_band TEXT NOT NULL DEFAULT 'P3_LOW',
  ADD COLUMN IF NOT EXISTS risk_accepted_until TIMESTAMPTZ;

ALTER TABLE public.findings DROP CONSTRAINT IF EXISTS findings_triage_status_check;
ALTER TABLE public.findings
  ADD CONSTRAINT findings_triage_status_check
  CHECK (triage_status IN ('open', 'in_progress', 'fixed', 'resolved', 'false_positive', 'risk_accepted'));

CREATE UNIQUE INDEX IF NOT EXISTS uq_findings_ws_service_fp
  ON public.findings (workspace_id, service_id, fingerprint);

-- 7. policy_gates: support both workspace policy definitions and scan evaluation verdicts
ALTER TABLE public.policy_gates
  ALTER COLUMN service_id DROP NOT NULL,
  ALTER COLUMN scan_run_id DROP NOT NULL,
  ADD COLUMN IF NOT EXISTS name TEXT,
  ADD COLUMN IF NOT EXISTS fail_closed BOOLEAN NOT NULL DEFAULT true,
  ADD COLUMN IF NOT EXISTS rules_json JSONB NOT NULL DEFAULT '{}'::jsonb,
  ADD COLUMN IF NOT EXISTS enabled BOOLEAN NOT NULL DEFAULT true;

-- 8. threat_intel_cache: explicit updated_at for bulk upsert
ALTER TABLE public.threat_intel_cache
  ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT now();

-- 9. audit_logs: actor_type, actor_email, reason (append-only)
ALTER TABLE public.audit_logs
  ADD COLUMN IF NOT EXISTS actor_type TEXT NOT NULL DEFAULT 'human',
  ADD COLUMN IF NOT EXISTS actor_email TEXT,
  ADD COLUMN IF NOT EXISTS reason TEXT;

-- 10. Performance Indexes
CREATE INDEX IF NOT EXISTS idx_findings_ws_risk_desc
  ON public.findings (workspace_id, risk_score DESC);

CREATE INDEX IF NOT EXISTS idx_findings_ws_status_first_seen
  ON public.findings (workspace_id, triage_status, first_seen_at);

CREATE INDEX IF NOT EXISTS idx_scan_runs_ws_created_desc
  ON public.scan_runs (workspace_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_audit_logs_ws_created_desc
  ON public.audit_logs (workspace_id, created_at DESC);
