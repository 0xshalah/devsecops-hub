-- Prune a restored database down to a single workspace (passed via psql -v ws='<uuid>').
-- Must ONLY run against a disposable restore database, never the primary database.
\set ON_ERROR_STOP on

BEGIN;
SELECT set_config('dsh.target_ws', :'ws', true);

DO $$
DECLARE
  v_ws text := current_setting('dsh.target_ws');
  v_exists boolean;
  r record;
BEGIN
  SELECT EXISTS(SELECT 1 FROM public.workspaces WHERE id::text = v_ws) INTO v_exists;
  IF NOT v_exists THEN
    RAISE EXCEPTION 'Target workspace % not found in restored database', v_ws;
  END IF;

  SET LOCAL session_replication_role = replica;

  FOR r IN
    SELECT table_name
    FROM information_schema.columns
    WHERE table_schema = 'public' AND column_name = 'workspace_id'
    ORDER BY table_name
  LOOP
    EXECUTE format('DELETE FROM public.%I WHERE workspace_id::text <> $1', r.table_name) USING v_ws;
  END LOOP;

  DELETE FROM public.workspaces WHERE id::text <> v_ws;

  IF to_regclass('public.account_deletion_requests') IS NOT NULL THEN
    DELETE FROM public.account_deletion_requests
    WHERE user_id NOT IN (
      SELECT user_id FROM public.workspace_memberships WHERE workspace_id::text = v_ws
    );
  END IF;

  IF to_regclass('public.webhook_deliveries') IS NOT NULL THEN
    DELETE FROM public.webhook_deliveries;
  END IF;

  IF to_regclass('realtime.messages') IS NOT NULL THEN
    DELETE FROM realtime.messages;
  END IF;

  IF to_regclass('auth.users') IS NOT NULL THEN
    DELETE FROM auth.users
    WHERE id NOT IN (
      SELECT user_id FROM public.workspace_memberships WHERE workspace_id::text = v_ws
    );
  END IF;

  SET LOCAL session_replication_role = origin;
END $$;

COMMIT;
