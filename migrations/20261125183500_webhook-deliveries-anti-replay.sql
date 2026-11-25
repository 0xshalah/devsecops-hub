-- Persistent webhook anti-replay table (stateless serverless ready)
CREATE TABLE IF NOT EXISTS public.webhook_deliveries (
    delivery_id TEXT PRIMARY KEY,
    provider TEXT NOT NULL,
    received_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_webhook_deliveries_expires_at
    ON public.webhook_deliveries (expires_at);

ALTER TABLE public.webhook_deliveries ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON public.webhook_deliveries FROM anon, authenticated;
