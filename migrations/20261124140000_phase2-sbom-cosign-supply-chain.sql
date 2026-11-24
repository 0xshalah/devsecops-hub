-- Phase 2 Supply Chain Migration: CycloneDX/SPDX SBOMs + Cosign/Sigstore Attestations
-- Hybrid Control Plane Security: RLS enabled on all 3 tables; ZERO direct client mutations.

CREATE TABLE IF NOT EXISTS public.sbom_documents (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  workspace_id UUID NOT NULL REFERENCES public.workspaces(id) ON DELETE CASCADE,
  service_id UUID NOT NULL REFERENCES public.services(id) ON DELETE CASCADE,
  scan_run_id UUID REFERENCES public.scan_runs(id) ON DELETE SET NULL,
  format TEXT NOT NULL CHECK (format IN ('cyclonedx', 'spdx')),
  spec_version TEXT NOT NULL DEFAULT '',
  serial_number_or_namespace TEXT NOT NULL DEFAULT '',
  tool_name TEXT NOT NULL DEFAULT '',
  tool_version TEXT NOT NULL DEFAULT '',
  artifact_digest TEXT NOT NULL DEFAULT '',
  git_sha TEXT NOT NULL DEFAULT '',
  component_count INTEGER NOT NULL DEFAULT 0 CHECK (component_count >= 0),
  storage_bucket TEXT,
  storage_key TEXT,
  document_sha256 TEXT NOT NULL DEFAULT '',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_sbom_documents_ws_svc_created
  ON public.sbom_documents (workspace_id, service_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_sbom_documents_ws_digest
  ON public.sbom_documents (workspace_id, artifact_digest);

CREATE TABLE IF NOT EXISTS public.sbom_components (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  workspace_id UUID NOT NULL REFERENCES public.workspaces(id) ON DELETE CASCADE,
  sbom_document_id UUID NOT NULL REFERENCES public.sbom_documents(id) ON DELETE CASCADE,
  service_id UUID NOT NULL REFERENCES public.services(id) ON DELETE CASCADE,
  name TEXT NOT NULL,
  version TEXT NOT NULL DEFAULT '',
  purl TEXT NOT NULL DEFAULT '',
  cpe TEXT,
  ecosystem TEXT NOT NULL DEFAULT 'unknown',
  supplier TEXT,
  license_expression TEXT,
  sha256_hash TEXT,
  is_direct BOOLEAN NOT NULL DEFAULT true,
  dependency_refs JSONB NOT NULL DEFAULT '[]'::jsonb
);

CREATE INDEX IF NOT EXISTS idx_sbom_components_ws_purl
  ON public.sbom_components (workspace_id, purl);
CREATE INDEX IF NOT EXISTS idx_sbom_components_ws_name_ver
  ON public.sbom_components (workspace_id, name, version);
CREATE INDEX IF NOT EXISTS idx_sbom_components_ws_ecosystem
  ON public.sbom_components (workspace_id, ecosystem);
CREATE INDEX IF NOT EXISTS idx_sbom_components_doc_id
  ON public.sbom_components (sbom_document_id);

CREATE TABLE IF NOT EXISTS public.artifact_attestations (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  workspace_id UUID NOT NULL REFERENCES public.workspaces(id) ON DELETE CASCADE,
  service_id UUID NOT NULL REFERENCES public.services(id) ON DELETE CASCADE,
  scan_run_id UUID REFERENCES public.scan_runs(id) ON DELETE SET NULL,
  image_ref TEXT NOT NULL,
  image_digest TEXT NOT NULL CHECK (image_digest ~ '^sha256:[a-f0-9]{64}$'),
  verification_status TEXT NOT NULL CHECK (verification_status IN ('verified', 'failed', 'unverified', 'unsigned')),
  signature_type TEXT NOT NULL DEFAULT 'sigstore_bundle' CHECK (signature_type IN ('sigstore_bundle', 'keyless_fulcio', 'public_key')),
  bundle_media_type TEXT,
  signer_identity TEXT,
  oidc_issuer TEXT,
  rekor_log_index BIGINT,
  rekor_log_id TEXT,
  predicate_types JSONB NOT NULL DEFAULT '[]'::jsonb,
  raw_verification_summary JSONB NOT NULL DEFAULT '{}'::jsonb,
  verified_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_artifact_attestations_ws_svc_created
  ON public.artifact_attestations (workspace_id, service_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_artifact_attestations_ws_digest
  ON public.artifact_attestations (workspace_id, image_digest);

-- Hardened RLS: tenant-scoped read-only for authenticated members, zero client writes
ALTER TABLE public.sbom_documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.sbom_components ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.artifact_attestations ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON public.sbom_documents FROM anon;
REVOKE ALL ON public.sbom_components FROM anon;
REVOKE ALL ON public.artifact_attestations FROM anon;

REVOKE INSERT, UPDATE, DELETE ON public.sbom_documents FROM authenticated;
REVOKE INSERT, UPDATE, DELETE ON public.sbom_components FROM authenticated;
REVOKE INSERT, UPDATE, DELETE ON public.artifact_attestations FROM authenticated;

DROP POLICY IF EXISTS sbom_documents_select ON public.sbom_documents;
CREATE POLICY sbom_documents_select ON public.sbom_documents
  FOR SELECT TO authenticated
  USING (
    EXISTS (
      SELECT 1 FROM public.workspace_memberships wm
      WHERE wm.workspace_id = sbom_documents.workspace_id
        AND wm.user_id = auth.uid()
    )
  );

DROP POLICY IF EXISTS sbom_components_select ON public.sbom_components;
CREATE POLICY sbom_components_select ON public.sbom_components
  FOR SELECT TO authenticated
  USING (
    EXISTS (
      SELECT 1 FROM public.workspace_memberships wm
      WHERE wm.workspace_id = sbom_components.workspace_id
        AND wm.user_id = auth.uid()
    )
  );

DROP POLICY IF EXISTS artifact_attestations_select ON public.artifact_attestations;
CREATE POLICY artifact_attestations_select ON public.artifact_attestations
  FOR SELECT TO authenticated
  USING (
    EXISTS (
      SELECT 1 FROM public.workspace_memberships wm
      WHERE wm.workspace_id = artifact_attestations.workspace_id
        AND wm.user_id = auth.uid()
    )
  );
