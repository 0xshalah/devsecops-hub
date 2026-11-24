-- Hybrid Architecture Hardening Migration: InsForge (Auth + Managed Postgres + RLS) + FastAPI Security Control Plane
-- Enforces strict PostgREST trust boundaries so all mutations and sensitive reads go through FastAPI.

-- 1. ci_connections: completely revoke direct PostgREST access from client roles (contains encrypted credentials)
DROP POLICY IF EXISTS ci_connections_select ON public.ci_connections;
DROP POLICY IF EXISTS ci_connections_manage ON public.ci_connections;
REVOKE ALL ON public.ci_connections FROM anon, authenticated;

-- 2. audit_logs: SELECT only for owner/appsec/auditor; deny all client-side INSERT/UPDATE/DELETE
DROP POLICY IF EXISTS audit_logs_insert ON public.audit_logs;
REVOKE INSERT, UPDATE, DELETE ON public.audit_logs FROM anon, authenticated;

-- 3. workspace_memberships: prevent self-escalation; SELECT only for workspace members; mutations via FastAPI/bootstrap only
DROP POLICY IF EXISTS memberships_manage ON public.workspace_memberships;
REVOKE INSERT, UPDATE, DELETE ON public.workspace_memberships FROM anon, authenticated;

-- 4. Domain & governance tables: read-only via PostgREST for future Realtime; all mutations strictly via FastAPI Control Plane
DROP POLICY IF EXISTS workspaces_insert ON public.workspaces;
DROP POLICY IF EXISTS workspaces_update ON public.workspaces;
DROP POLICY IF EXISTS settings_manage ON public.workspace_settings;
DROP POLICY IF EXISTS services_manage ON public.services;
DROP POLICY IF EXISTS scan_runs_insert ON public.scan_runs;
DROP POLICY IF EXISTS findings_write ON public.findings;
DROP POLICY IF EXISTS findings_triage_update ON public.findings;
DROP POLICY IF EXISTS risk_scores_insert ON public.risk_scores;
DROP POLICY IF EXISTS policy_gates_insert ON public.policy_gates;

REVOKE INSERT, UPDATE, DELETE ON public.workspaces FROM anon, authenticated;
REVOKE INSERT, UPDATE, DELETE ON public.workspace_settings FROM anon, authenticated;
REVOKE INSERT, UPDATE, DELETE ON public.services FROM anon, authenticated;
REVOKE INSERT, UPDATE, DELETE ON public.scan_runs FROM anon, authenticated;
REVOKE INSERT, UPDATE, DELETE ON public.findings FROM anon, authenticated;
REVOKE INSERT, UPDATE, DELETE ON public.risk_scores FROM anon, authenticated;
REVOKE INSERT, UPDATE, DELETE ON public.policy_gates FROM anon, authenticated;
REVOKE INSERT, UPDATE, DELETE ON public.threat_intel_cache FROM anon, authenticated;

-- 5. Idempotent personal workspace bootstrap helper (callable by auth trigger or FastAPI server-side)
CREATE OR REPLACE FUNCTION public.bootstrap_personal_workspace(target_user_id UUID, user_email TEXT DEFAULT NULL)
RETURNS UUID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, auth
AS $$
DECLARE
  existing_ws_id UUID;
  new_ws_id UUID;
  base_label TEXT;
  ws_slug TEXT;
BEGIN
  SELECT wm.workspace_id INTO existing_ws_id
  FROM public.workspace_memberships wm
  WHERE wm.user_id = target_user_id
  ORDER BY wm.created_at ASC
  LIMIT 1;

  IF existing_ws_id IS NOT NULL THEN
    RETURN existing_ws_id;
  END IF;

  base_label := COALESCE(NULLIF(split_part(COALESCE(user_email, ''), '@', 1), ''), 'personal');
  ws_slug := lower(regexp_replace(base_label, '[^a-zA-Z0-9]+', '-', 'g')) || '-' || substr(replace(target_user_id::text, '-', ''), 1, 8);

  INSERT INTO public.workspaces (name, slug, created_by)
  VALUES (initcap(base_label) || ' Workspace', ws_slug, target_user_id)
  RETURNING id INTO new_ws_id;

  INSERT INTO public.workspace_memberships (workspace_id, user_id, role)
  VALUES (new_ws_id, target_user_id, 'owner')
  ON CONFLICT (workspace_id, user_id) DO NOTHING;

  INSERT INTO public.workspace_settings (workspace_id, updated_by)
  VALUES (new_ws_id, target_user_id)
  ON CONFLICT (workspace_id) DO NOTHING;

  RETURN new_ws_id;
END;
$$;

REVOKE ALL ON FUNCTION public.bootstrap_personal_workspace(UUID, TEXT) FROM PUBLIC, anon, authenticated;

CREATE OR REPLACE FUNCTION public.handle_new_auth_user()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, auth
AS $$
BEGIN
  PERFORM public.bootstrap_personal_workspace(NEW.id, NEW.email);
  RETURN NEW;
END;
$$;

REVOKE ALL ON FUNCTION public.handle_new_auth_user() FROM PUBLIC, anon, authenticated;

DROP TRIGGER IF EXISTS on_auth_user_created_bootstrap_workspace ON auth.users;
CREATE TRIGGER on_auth_user_created_bootstrap_workspace
  AFTER INSERT ON auth.users
  FOR EACH ROW
  EXECUTE FUNCTION public.handle_new_auth_user();
