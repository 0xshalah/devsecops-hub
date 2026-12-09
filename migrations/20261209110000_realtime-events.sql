-- Self-hosted realtime event outbox and replay cursors (Phase R1)

CREATE TABLE IF NOT EXISTS realtime_events (
  id UUID PRIMARY KEY,
  sequence BIGSERIAL NOT NULL UNIQUE,
  workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  event_type TEXT NOT NULL,
  resource_type TEXT NOT NULL,
  resource_id TEXT NULL,
  payload JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  expires_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_realtime_events_ws_seq
  ON realtime_events(workspace_id, sequence);
CREATE INDEX IF NOT EXISTS idx_realtime_events_expiry
  ON realtime_events(expires_at);

CREATE TABLE IF NOT EXISTS realtime_event_cursors (
  id UUID PRIMARY KEY,
  workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  user_id UUID NULL,
  last_sequence BIGINT NOT NULL DEFAULT 0,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (workspace_id, user_id)
);

CREATE INDEX IF NOT EXISTS idx_realtime_event_cursors_ws
  ON realtime_event_cursors(workspace_id);

ALTER TABLE realtime_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE realtime_event_cursors ENABLE ROW LEVEL SECURITY;

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_policies WHERE schemaname = 'public' AND tablename = 'realtime_events' AND policyname = 'tenant_isolation_realtime_events'
  ) THEN
    CREATE POLICY tenant_isolation_realtime_events ON realtime_events
      USING (workspace_id = NULLIF(current_setting('app.current_workspace_id', true), '')::uuid)
      WITH CHECK (workspace_id = NULLIF(current_setting('app.current_workspace_id', true), '')::uuid);
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM pg_policies WHERE schemaname = 'public' AND tablename = 'realtime_event_cursors' AND policyname = 'tenant_isolation_realtime_event_cursors'
  ) THEN
    CREATE POLICY tenant_isolation_realtime_event_cursors ON realtime_event_cursors
      USING (workspace_id = NULLIF(current_setting('app.current_workspace_id', true), '')::uuid)
      WITH CHECK (workspace_id = NULLIF(current_setting('app.current_workspace_id', true), '')::uuid);
  END IF;
END
$$;
