-- Hybrid Jenkins targets: tag every connector, bind services to a target + job, and keep an
-- auditable attempt log so a failed primary controller does not disappear into a toast.

ALTER TABLE public.ci_connections
    ADD COLUMN IF NOT EXISTS environment TEXT NOT NULL DEFAULT 'cloud',
    ADD COLUMN IF NOT EXISTS priority INTEGER NOT NULL DEFAULT 100,
    ADD COLUMN IF NOT EXISTS is_default BOOLEAN NOT NULL DEFAULT false,
    ADD COLUMN IF NOT EXISTS timeout_seconds INTEGER NOT NULL DEFAULT 10;

-- Existing laptop controllers become local automatically; public tunnels stay cloud until tagged.
UPDATE public.ci_connections
SET environment = 'local'
WHERE environment = 'cloud'
  AND base_url ~ '^https?://(127\.0\.0\.1|localhost)([:/]|$)';

CREATE UNIQUE INDEX IF NOT EXISTS uq_ci_default_per_workspace
    ON public.ci_connections (workspace_id)
    WHERE is_default;

CREATE TABLE IF NOT EXISTS public.service_ci_targets (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id UUID NOT NULL REFERENCES public.workspaces(id) ON DELETE CASCADE,
    service_id UUID NOT NULL REFERENCES public.services(id) ON DELETE CASCADE,
    connector_id UUID NOT NULL REFERENCES public.ci_connections(id) ON DELETE CASCADE,
    job_name TEXT NOT NULL,
    priority INTEGER NOT NULL DEFAULT 100,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_service_ci_target UNIQUE (workspace_id, service_id, connector_id)
);

CREATE INDEX IF NOT EXISTS idx_service_ci_targets_lookup
    ON public.service_ci_targets (workspace_id, service_id, priority);

CREATE TABLE IF NOT EXISTS public.ci_build_triggers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id UUID NOT NULL REFERENCES public.workspaces(id) ON DELETE CASCADE,
    service_id UUID NULL REFERENCES public.services(id) ON DELETE SET NULL,
    connector_id UUID NULL REFERENCES public.ci_connections(id) ON DELETE SET NULL,
    job_name TEXT NOT NULL,
    status TEXT NOT NULL,
    queue_url TEXT NULL,
    attempts_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    error_sanitized TEXT NULL,
    actor_id UUID NULL,
    actor_email TEXT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_ci_build_triggers_ws_created
    ON public.ci_build_triggers (workspace_id, created_at DESC);

-- Preserve the old one-connector-per-service link where it already exists.
INSERT INTO public.service_ci_targets (workspace_id, service_id, connector_id, job_name, priority)
SELECT
    s.workspace_id,
    s.id,
    s.ci_connection_id,
    COALESCE(NULLIF(c.config_json ->> 'job_name', ''), c.display_name),
    100
FROM public.services s
JOIN public.ci_connections c ON c.id = s.ci_connection_id
WHERE s.ci_connection_id IS NOT NULL
ON CONFLICT (workspace_id, service_id, connector_id) DO NOTHING;
