-- Saved views: a named, reusable filter combination (findings first, scope-ready for more lists).

CREATE TABLE IF NOT EXISTS public.saved_views (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id UUID NOT NULL REFERENCES public.workspaces(id) ON DELETE CASCADE,
    user_id UUID NULL,
    name TEXT NOT NULL,
    scope TEXT NOT NULL DEFAULT 'findings',
    query JSONB NOT NULL DEFAULT '{}'::jsonb,
    is_shared BOOLEAN NOT NULL DEFAULT false,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_saved_views_name
    ON public.saved_views (workspace_id, scope, lower(name));

CREATE INDEX IF NOT EXISTS idx_saved_views_owner
    ON public.saved_views (workspace_id, scope, user_id, created_at DESC);

ALTER TABLE public.saved_views ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.saved_views FROM anon, authenticated;
