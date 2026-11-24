-- Phase 3 Migration: Scoped MCP Tokens & Outbound Notification Channels (Slack, Discord, WhatsApp)
-- Hardened RLS: Both tables contain credential hashes or encrypted webhook secrets;
-- RLS is enabled and ALL direct PostgREST access from anon & authenticated is revoked.

CREATE TABLE IF NOT EXISTS public.mcp_tokens (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  workspace_id UUID NOT NULL REFERENCES public.workspaces(id) ON DELETE CASCADE,
  created_by_user_id UUID,
  name TEXT NOT NULL,
  token_prefix TEXT NOT NULL,
  token_hash TEXT NOT NULL UNIQUE,
  scopes JSONB NOT NULL DEFAULT '["mcp:read"]'::jsonb,
  expires_at TIMESTAMPTZ NOT NULL,
  revoked_at TIMESTAMPTZ,
  last_used_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_mcp_tokens_ws_revoked
  ON public.mcp_tokens (workspace_id, revoked_at);
CREATE INDEX IF NOT EXISTS idx_mcp_tokens_hash
  ON public.mcp_tokens (token_hash);

CREATE TABLE IF NOT EXISTS public.notification_channels (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  workspace_id UUID NOT NULL REFERENCES public.workspaces(id) ON DELETE CASCADE,
  provider TEXT NOT NULL CHECK (provider IN ('slack', 'discord', 'whatsapp')),
  name TEXT NOT NULL,
  is_enabled BOOLEAN NOT NULL DEFAULT true,
  encrypted_config TEXT NOT NULL,
  routing_rules JSONB NOT NULL DEFAULT '{"on_policy_fail": true, "on_kev_detected": true, "on_sla_breach": false, "min_severity": "high", "cooldown_minutes": 15}'::jsonb,
  last_sent_at TIMESTAMPTZ,
  last_error_sanitized TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_notification_channels_ws_provider_enabled
  ON public.notification_channels (workspace_id, provider, is_enabled);

-- Hardened RLS: strict server-side FastAPI control plane only; zero client PostgREST access
ALTER TABLE public.mcp_tokens ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.notification_channels ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON public.mcp_tokens FROM anon, authenticated;
REVOKE ALL ON public.notification_channels FROM anon, authenticated;
