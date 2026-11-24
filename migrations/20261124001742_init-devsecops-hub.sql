-- DevSecOps Hub initial PostgreSQL schema and Row-Level Security (RLS)
-- Canonical entities: services, scan_runs, findings, risk_scores, policy_gates
-- Multi-tenant RBAC: workspaces, workspace_memberships (auth.users), workspace_settings, ci_connections, threat_intel_cache, audit_logs

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- 1. Workspaces & Memberships (linked to InsForge auth.users)
CREATE TABLE IF NOT EXISTS public.workspaces (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name TEXT NOT NULL,
  slug TEXT NOT NULL UNIQUE,
  created_by UUID REFERENCES auth.users(id) ON DELETE SET NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.workspace_memberships (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  workspace_id UUID NOT NULL REFERENCES public.workspaces(id) ON DELETE CASCADE,
  user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  role TEXT NOT NULL CHECK (role IN ('owner', 'appsec', 'developer', 'auditor')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (workspace_id, user_id)
);

CREATE TABLE IF NOT EXISTS public.workspace_settings (
  workspace_id UUID PRIMARY KEY REFERENCES public.workspaces(id) ON DELETE CASCADE,
  default_sla_critical_days INTEGER NOT NULL DEFAULT 7,
  default_sla_high_days INTEGER NOT NULL DEFAULT 30,
  default_sla_medium_days INTEGER NOT NULL DEFAULT 90,
  default_sla_low_days INTEGER NOT NULL DEFAULT 180,
  kev_sla_override_days INTEGER NOT NULL DEFAULT 3,
  block_on_kev BOOLEAN NOT NULL DEFAULT true,
  block_on_critical_count INTEGER NOT NULL DEFAULT 1,
  updated_by UUID REFERENCES auth.users(id) ON DELETE SET NULL,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 2. CI/CD & Scanner Connectors (encrypted secret blobs managed by backend)
CREATE TABLE IF NOT EXISTS public.ci_connections (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  workspace_id UUID NOT NULL REFERENCES public.workspaces(id) ON DELETE CASCADE,
  provider TEXT NOT NULL CHECK (provider IN ('github', 'gitlab', 'jenkins', 'sonarqube', 'snyk', 'trivy')),
  display_name TEXT NOT NULL,
  base_url TEXT NOT NULL,
  credentials_ciphertext TEXT NOT NULL,
  webhook_secret_ciphertext TEXT,
  is_active BOOLEAN NOT NULL DEFAULT true,
  last_health_status TEXT NOT NULL DEFAULT 'unknown',
  last_health_checked_at TIMESTAMPTZ,
  last_sync_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 3. Canonical Entity: Service
CREATE TABLE IF NOT EXISTS public.services (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  workspace_id UUID NOT NULL REFERENCES public.workspaces(id) ON DELETE CASCADE,
  name TEXT NOT NULL,
  repo_url TEXT,
  owner_team TEXT,
  exposure TEXT NOT NULL DEFAULT 'internal' CHECK (exposure IN ('internet_facing', 'internal', 'isolated')),
  criticality TEXT NOT NULL DEFAULT 'medium' CHECK (criticality IN ('critical', 'high', 'medium', 'low')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (workspace_id, name)
);

-- 4. Canonical Entity: ScanRun (4-tuple idempotency)
CREATE TABLE IF NOT EXISTS public.scan_runs (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  workspace_id UUID NOT NULL REFERENCES public.workspaces(id) ON DELETE CASCADE,
  service_id UUID NOT NULL REFERENCES public.services(id) ON DELETE CASCADE,
  provider TEXT NOT NULL,
  external_run_id TEXT NOT NULL,
  scanner_name TEXT NOT NULL,
  branch TEXT,
  commit_sha TEXT,
  status TEXT NOT NULL DEFAULT 'completed' CHECK (status IN ('queued', 'running', 'completed', 'failed')),
  sarif_artifact_key TEXT,
  sbom_artifact_key TEXT,
  findings_count INTEGER NOT NULL DEFAULT 0,
  started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  completed_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (workspace_id, service_id, provider, external_run_id)
);

-- 5. Canonical Entity: Finding (SARIF fingerprint dedup + RBVM + triage lifecycle)
CREATE TABLE IF NOT EXISTS public.findings (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  workspace_id UUID NOT NULL REFERENCES public.workspaces(id) ON DELETE CASCADE,
  service_id UUID NOT NULL REFERENCES public.services(id) ON DELETE CASCADE,
  latest_scan_run_id UUID REFERENCES public.scan_runs(id) ON DELETE SET NULL,
  fingerprint TEXT NOT NULL,
  rule_id TEXT NOT NULL,
  title TEXT NOT NULL,
  description TEXT,
  file_path TEXT NOT NULL,
  start_line INTEGER NOT NULL DEFAULT 1,
  severity TEXT NOT NULL CHECK (severity IN ('critical', 'high', 'medium', 'low', 'info')),
  cve_id TEXT,
  cwe_id TEXT,
  owasp_category TEXT,
  cvss_score NUMERIC(4,2) NOT NULL DEFAULT 0.0,
  epss_score NUMERIC(6,5) NOT NULL DEFAULT 0.0,
  in_kev BOOLEAN NOT NULL DEFAULT false,
  risk_score NUMERIC(5,2) NOT NULL DEFAULT 0.0,
  risk_tier TEXT NOT NULL DEFAULT 'low' CHECK (risk_tier IN ('critical', 'high', 'medium', 'low')),
  triage_status TEXT NOT NULL DEFAULT 'open' CHECK (triage_status IN ('open', 'in_progress', 'fixed', 'false_positive', 'risk_accepted')),
  triage_reason TEXT,
  assigned_to UUID REFERENCES auth.users(id) ON DELETE SET NULL,
  first_seen_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  last_seen_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  sla_due_at TIMESTAMPTZ,
  resolved_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (workspace_id, fingerprint)
);

-- 6. Canonical Entity: RiskScore (time-series snapshots for burn-down & service posture)
CREATE TABLE IF NOT EXISTS public.risk_scores (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  workspace_id UUID NOT NULL REFERENCES public.workspaces(id) ON DELETE CASCADE,
  service_id UUID REFERENCES public.services(id) ON DELETE CASCADE,
  score NUMERIC(5,2) NOT NULL,
  open_critical INTEGER NOT NULL DEFAULT 0,
  open_high INTEGER NOT NULL DEFAULT 0,
  open_medium INTEGER NOT NULL DEFAULT 0,
  open_low INTEGER NOT NULL DEFAULT 0,
  open_kev INTEGER NOT NULL DEFAULT 0,
  computed_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 7. Canonical Entity: PolicyGate
CREATE TABLE IF NOT EXISTS public.policy_gates (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  workspace_id UUID NOT NULL REFERENCES public.workspaces(id) ON DELETE CASCADE,
  service_id UUID NOT NULL REFERENCES public.services(id) ON DELETE CASCADE,
  scan_run_id UUID NOT NULL REFERENCES public.scan_runs(id) ON DELETE CASCADE,
  decision TEXT NOT NULL CHECK (decision IN ('pass', 'warn', 'block')),
  blocking_findings_count INTEGER NOT NULL DEFAULT 0,
  reasons JSONB NOT NULL DEFAULT '[]'::jsonb,
  evaluated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 8. Threat Intelligence Cache (FIRST EPSS & CISA KEV)
CREATE TABLE IF NOT EXISTS public.threat_intel_cache (
  cve_id TEXT PRIMARY KEY,
  epss_score NUMERIC(6,5) NOT NULL DEFAULT 0.0,
  epss_percentile NUMERIC(6,5),
  in_kev BOOLEAN NOT NULL DEFAULT false,
  kev_date_added DATE,
  kev_due_date DATE,
  fetched_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 9. Audit Logs (append-only governance trail)
CREATE TABLE IF NOT EXISTS public.audit_logs (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  workspace_id UUID NOT NULL REFERENCES public.workspaces(id) ON DELETE CASCADE,
  actor_id UUID REFERENCES auth.users(id) ON DELETE SET NULL,
  action TEXT NOT NULL,
  resource_type TEXT NOT NULL,
  resource_id TEXT,
  metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Indexes
CREATE INDEX IF NOT EXISTS idx_memberships_user ON public.workspace_memberships(user_id);
CREATE INDEX IF NOT EXISTS idx_services_workspace ON public.services(workspace_id);
CREATE INDEX IF NOT EXISTS idx_scan_runs_service ON public.scan_runs(workspace_id, service_id, started_at DESC);
CREATE INDEX IF NOT EXISTS idx_findings_workspace_status_risk ON public.findings(workspace_id, triage_status, risk_score DESC);
CREATE INDEX IF NOT EXISTS idx_findings_service ON public.findings(service_id);
CREATE INDEX IF NOT EXISTS idx_findings_kev ON public.findings(workspace_id, in_kev) WHERE in_kev = true;
CREATE INDEX IF NOT EXISTS idx_risk_scores_workspace_time ON public.risk_scores(workspace_id, computed_at DESC);
CREATE INDEX IF NOT EXISTS idx_policy_gates_workspace_time ON public.policy_gates(workspace_id, evaluated_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_logs_workspace_time ON public.audit_logs(workspace_id, created_at DESC);

-- SECURITY DEFINER RLS helper functions (avoid recursion on workspace_memberships)
CREATE OR REPLACE FUNCTION public.is_workspace_member(target_workspace_id UUID)
RETURNS BOOLEAN
LANGUAGE sql
SECURITY DEFINER
STABLE
SET search_path = public, auth
AS $$
  SELECT EXISTS (
    SELECT 1
    FROM public.workspace_memberships wm
    WHERE wm.workspace_id = target_workspace_id
      AND wm.user_id = auth.uid()
  );
$$;

CREATE OR REPLACE FUNCTION public.workspace_role(target_workspace_id UUID)
RETURNS TEXT
LANGUAGE sql
SECURITY DEFINER
STABLE
SET search_path = public, auth
AS $$
  SELECT wm.role
  FROM public.workspace_memberships wm
  WHERE wm.workspace_id = target_workspace_id
    AND wm.user_id = auth.uid()
  LIMIT 1;
$$;

-- Grants for InsForge PostgREST roles
GRANT USAGE ON SCHEMA public TO authenticated, anon;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO authenticated;
GRANT SELECT ON public.threat_intel_cache TO anon;
GRANT EXECUTE ON FUNCTION public.is_workspace_member(UUID) TO authenticated;
GRANT EXECUTE ON FUNCTION public.workspace_role(UUID) TO authenticated;

-- Enable RLS on all tables
ALTER TABLE public.workspaces ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.workspace_memberships ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.workspace_settings ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ci_connections ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.services ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.scan_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.findings ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.risk_scores ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.policy_gates ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.threat_intel_cache ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.audit_logs ENABLE ROW LEVEL SECURITY;

-- RLS Policies
CREATE POLICY workspaces_select ON public.workspaces
  FOR SELECT TO authenticated
  USING (public.is_workspace_member(id));

CREATE POLICY workspaces_insert ON public.workspaces
  FOR INSERT TO authenticated
  WITH CHECK (created_by = auth.uid());

CREATE POLICY workspaces_update ON public.workspaces
  FOR UPDATE TO authenticated
  USING (public.workspace_role(id) = 'owner')
  WITH CHECK (public.workspace_role(id) = 'owner');

CREATE POLICY memberships_select ON public.workspace_memberships
  FOR SELECT TO authenticated
  USING (public.is_workspace_member(workspace_id));

CREATE POLICY memberships_manage ON public.workspace_memberships
  FOR ALL TO authenticated
  USING (public.workspace_role(workspace_id) = 'owner')
  WITH CHECK (public.workspace_role(workspace_id) = 'owner');

CREATE POLICY settings_select ON public.workspace_settings
  FOR SELECT TO authenticated
  USING (public.is_workspace_member(workspace_id));

CREATE POLICY settings_manage ON public.workspace_settings
  FOR ALL TO authenticated
  USING (public.workspace_role(workspace_id) IN ('owner', 'appsec'))
  WITH CHECK (public.workspace_role(workspace_id) IN ('owner', 'appsec'));

CREATE POLICY ci_connections_select ON public.ci_connections
  FOR SELECT TO authenticated
  USING (public.workspace_role(workspace_id) IN ('owner', 'appsec'));

CREATE POLICY ci_connections_manage ON public.ci_connections
  FOR ALL TO authenticated
  USING (public.workspace_role(workspace_id) IN ('owner', 'appsec'))
  WITH CHECK (public.workspace_role(workspace_id) IN ('owner', 'appsec'));

CREATE POLICY services_select ON public.services
  FOR SELECT TO authenticated
  USING (public.is_workspace_member(workspace_id));

CREATE POLICY services_manage ON public.services
  FOR ALL TO authenticated
  USING (public.workspace_role(workspace_id) IN ('owner', 'appsec'))
  WITH CHECK (public.workspace_role(workspace_id) IN ('owner', 'appsec'));

CREATE POLICY scan_runs_select ON public.scan_runs
  FOR SELECT TO authenticated
  USING (public.is_workspace_member(workspace_id));

CREATE POLICY scan_runs_insert ON public.scan_runs
  FOR INSERT TO authenticated
  WITH CHECK (public.workspace_role(workspace_id) IN ('owner', 'appsec', 'developer'));

CREATE POLICY findings_select ON public.findings
  FOR SELECT TO authenticated
  USING (public.is_workspace_member(workspace_id));

CREATE POLICY findings_write ON public.findings
  FOR INSERT TO authenticated
  WITH CHECK (public.workspace_role(workspace_id) IN ('owner', 'appsec'));

CREATE POLICY findings_triage_update ON public.findings
  FOR UPDATE TO authenticated
  USING (public.workspace_role(workspace_id) IN ('owner', 'appsec', 'developer'))
  WITH CHECK (public.workspace_role(workspace_id) IN ('owner', 'appsec', 'developer'));

CREATE POLICY risk_scores_select ON public.risk_scores
  FOR SELECT TO authenticated
  USING (public.is_workspace_member(workspace_id));

CREATE POLICY risk_scores_insert ON public.risk_scores
  FOR INSERT TO authenticated
  WITH CHECK (public.workspace_role(workspace_id) IN ('owner', 'appsec'));

CREATE POLICY policy_gates_select ON public.policy_gates
  FOR SELECT TO authenticated
  USING (public.is_workspace_member(workspace_id));

CREATE POLICY policy_gates_insert ON public.policy_gates
  FOR INSERT TO authenticated
  WITH CHECK (public.workspace_role(workspace_id) IN ('owner', 'appsec'));

CREATE POLICY threat_intel_select ON public.threat_intel_cache
  FOR SELECT TO authenticated, anon
  USING (true);

CREATE POLICY audit_logs_select ON public.audit_logs
  FOR SELECT TO authenticated
  USING (public.workspace_role(workspace_id) IN ('owner', 'appsec', 'auditor'));

CREATE POLICY audit_logs_insert ON public.audit_logs
  FOR INSERT TO authenticated
  WITH CHECK (public.is_workspace_member(workspace_id));
