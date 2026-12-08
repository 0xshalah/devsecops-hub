-- Local staging emulation of InsForge-managed schemas (auth.*, realtime.*) for vanilla Postgres 16.
CREATE EXTENSION IF NOT EXISTS pgcrypto;

DO $$ BEGIN CREATE ROLE anon NOLOGIN; EXCEPTION WHEN duplicate_object THEN NULL; END $$;
DO $$ BEGIN CREATE ROLE authenticated NOLOGIN; EXCEPTION WHEN duplicate_object THEN NULL; END $$;

CREATE SCHEMA IF NOT EXISTS auth;

CREATE TABLE IF NOT EXISTS auth.users (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  email TEXT UNIQUE,
  profile JSONB NOT NULL DEFAULT '{}'::jsonb,
  raw_user_meta_data JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE OR REPLACE FUNCTION auth.uid() RETURNS UUID
LANGUAGE sql STABLE AS $$
  SELECT NULLIF(current_setting('request.jwt.claim.sub', true), '')::uuid
$$;

CREATE SCHEMA IF NOT EXISTS realtime;

CREATE TABLE IF NOT EXISTS realtime.channels (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  pattern TEXT NOT NULL UNIQUE,
  description TEXT,
  enabled BOOLEAN NOT NULL DEFAULT true,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS realtime.messages (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  topic TEXT,
  extension TEXT NOT NULL DEFAULT 'broadcast',
  event TEXT,
  payload JSONB,
  inserted_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE OR REPLACE FUNCTION realtime.channel_name() RETURNS TEXT
LANGUAGE sql STABLE AS $$
  SELECT coalesce(current_setting('realtime.channel_name', true), '')
$$;

CREATE OR REPLACE FUNCTION realtime.publish(channel TEXT, event TEXT, payload JSONB)
RETURNS VOID
LANGUAGE plpgsql AS $$
BEGIN
  INSERT INTO realtime.messages (topic, event, payload) VALUES (channel, event, payload);
END;
$$;
