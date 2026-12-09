-- Rollback self-hosted realtime event outbox and replay cursors (Phase R1)

DROP TABLE IF EXISTS realtime_event_cursors;
DROP TABLE IF EXISTS realtime_events;
