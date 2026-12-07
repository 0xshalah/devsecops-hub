-- Verify per-table tenant and foreign row counts for workspace :'ws'.
-- Run with: psql -q -A -t -F '|' -v ON_ERROR_STOP=1 -v ws='<uuid>'
\set ON_ERROR_STOP on

BEGIN;
CREATE TEMP TABLE _dsh_target_ws (ws text NOT NULL) ON COMMIT DROP;
INSERT INTO _dsh_target_ws VALUES (:'ws');

CREATE TEMP TABLE _dsh_tenant_verify (
  table_name text NOT NULL,
  ws_count bigint NOT NULL,
  foreign_count bigint NOT NULL
) ON COMMIT DROP;

DO $$
DECLARE
  v_ws text;
  v_ws_cnt bigint;
  v_for_cnt bigint;
  r record;
BEGIN
  SELECT ws INTO v_ws FROM _dsh_target_ws LIMIT 1;

  SELECT count(*) FILTER (WHERE id::text = v_ws),
         count(*) FILTER (WHERE id::text <> v_ws)
    INTO v_ws_cnt, v_for_cnt
    FROM public.workspaces;
  INSERT INTO _dsh_tenant_verify VALUES ('public.workspaces', v_ws_cnt, v_for_cnt);

  FOR r IN
    SELECT table_name
    FROM information_schema.columns
    WHERE table_schema = 'public' AND column_name = 'workspace_id'
    ORDER BY table_name
  LOOP
    EXECUTE format(
      'SELECT count(*) FILTER (WHERE workspace_id::text = $1), count(*) FILTER (WHERE workspace_id::text <> $1) FROM public.%I',
      r.table_name
    ) INTO v_ws_cnt, v_for_cnt USING v_ws;
    INSERT INTO _dsh_tenant_verify VALUES ('public.' || r.table_name, v_ws_cnt, v_for_cnt);
  END LOOP;

  IF to_regclass('public.account_deletion_requests') IS NOT NULL THEN
    SELECT count(*) FILTER (WHERE user_id IN (SELECT user_id FROM public.workspace_memberships WHERE workspace_id::text = v_ws)),
           count(*) FILTER (WHERE user_id NOT IN (SELECT user_id FROM public.workspace_memberships WHERE workspace_id::text = v_ws))
      INTO v_ws_cnt, v_for_cnt
      FROM public.account_deletion_requests;
    INSERT INTO _dsh_tenant_verify VALUES ('public.account_deletion_requests', v_ws_cnt, v_for_cnt);
  END IF;

  IF to_regclass('auth.users') IS NOT NULL THEN
    SELECT count(*) FILTER (WHERE id IN (SELECT user_id FROM public.workspace_memberships WHERE workspace_id::text = v_ws)),
           count(*) FILTER (WHERE id NOT IN (SELECT user_id FROM public.workspace_memberships WHERE workspace_id::text = v_ws))
      INTO v_ws_cnt, v_for_cnt
      FROM auth.users;
    INSERT INTO _dsh_tenant_verify VALUES ('auth.users', v_ws_cnt, v_for_cnt);
  END IF;
END $$;

SELECT table_name, ws_count, foreign_count FROM _dsh_tenant_verify ORDER BY table_name;
COMMIT;
