-- Batch 3: InsForge Realtime (Read-Only scan_runs:%) + Private SARIF Storage Archive Metadata

-- 1. Add SARIF archive metadata columns to public.scan_runs
ALTER TABLE public.scan_runs
  ADD COLUMN IF NOT EXISTS sarif_storage_bucket TEXT,
  ADD COLUMN IF NOT EXISTS sarif_storage_key TEXT,
  ADD COLUMN IF NOT EXISTS sarif_sha256 TEXT,
  ADD COLUMN IF NOT EXISTS sarif_size_bytes BIGINT,
  ADD COLUMN IF NOT EXISTS sarif_archive_status TEXT NOT NULL DEFAULT 'pending',
  ADD COLUMN IF NOT EXISTS sarif_archived_at TIMESTAMPTZ,
  ADD COLUMN IF NOT EXISTS sarif_pruned_at TIMESTAMPTZ,
  ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT now();

ALTER TABLE public.scan_runs DROP CONSTRAINT IF EXISTS scan_runs_sarif_archive_status_check;
ALTER TABLE public.scan_runs
  ADD CONSTRAINT scan_runs_sarif_archive_status_check
  CHECK (sarif_archive_status IN ('pending', 'archived', 'failed', 'pruned'));

CREATE INDEX IF NOT EXISTS idx_scan_runs_retention
  ON public.scan_runs (workspace_id, sarif_archive_status, sarif_archived_at)
  WHERE sarif_archive_status = 'archived';

-- 2. Register read-only Realtime channel pattern for workspace-scoped scan_runs
INSERT INTO realtime.channels (pattern, description, enabled)
VALUES ('scan_runs:%', 'Read-only live scan run updates per workspace', true)
ON CONFLICT (pattern) DO UPDATE
  SET description = EXCLUDED.description,
      enabled = true;

-- 3. Strict RLS on realtime.channels (workspace members SELECT only) & realtime.messages (deny client INSERT)
ALTER TABLE realtime.channels ENABLE ROW LEVEL SECURITY;
ALTER TABLE realtime.messages ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS scan_runs_channel_select ON realtime.channels;
CREATE POLICY scan_runs_channel_select ON realtime.channels
  FOR SELECT TO authenticated
  USING (
    pattern = 'scan_runs:%'
    AND public.is_workspace_member(NULLIF(split_part(realtime.channel_name(), ':', 2), '')::uuid)
  );

-- Explicitly ensure client roles cannot forge/publish events to scan_runs:%
DROP POLICY IF EXISTS scan_runs_messages_insert ON realtime.messages;
REVOKE INSERT, UPDATE, DELETE ON realtime.messages FROM anon, authenticated;

-- 4. Database Trigger: publish sanitized minimal scan_run payload to Realtime
CREATE OR REPLACE FUNCTION public.notify_scan_run_change()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, realtime
AS $$
DECLARE
  payload JSONB;
BEGIN
  payload := jsonb_build_object(
    'id', NEW.id::text,
    'workspace_id', NEW.workspace_id::text,
    'service_id', NEW.service_id::text,
    'scanner_name', NEW.scanner_name,
    'external_run_id', NEW.external_run_id,
    'git_sha', COALESCE(NEW.commit_sha, ''),
    'status', NEW.status,
    'policy_verdict', NEW.gate_decision,
    'findings_summary', jsonb_build_object('total', NEW.findings_count),
    'sarif_archive_status', NEW.sarif_archive_status,
    'created_at', NEW.created_at,
    'updated_at', NEW.updated_at
  );

  PERFORM realtime.publish(
    'scan_runs:' || NEW.workspace_id::text,
    lower(TG_OP) || '_scan_run',
    payload
  );
  RETURN NEW;
END;
$$;

REVOKE ALL ON FUNCTION public.notify_scan_run_change() FROM PUBLIC, anon, authenticated;

DROP TRIGGER IF EXISTS trg_scan_runs_realtime_notify ON public.scan_runs;
CREATE TRIGGER trg_scan_runs_realtime_notify
  AFTER INSERT OR UPDATE ON public.scan_runs
  FOR EACH ROW
  EXECUTE FUNCTION public.notify_scan_run_change();
