-- Deterministic large-tenant benchmark seed: 100 services + 100,000 findings.
-- Must ONLY run against a disposable performance database (e.g., devsecops_perf_100k).
\set ON_ERROR_STOP on

BEGIN;

DO $$
BEGIN
  IF to_regclass('auth.users') IS NOT NULL THEN
    INSERT INTO auth.users (id, email)
    VALUES ('22222222-2222-4222-8222-222222222222'::uuid, 'perf-100k@bench.local')
    ON CONFLICT (id) DO NOTHING;
  END IF;
END $$;

INSERT INTO public.workspaces (id, name, slug, mode, created_by)
VALUES (
  '11111111-1111-4111-8111-111111111111'::uuid,
  'Perf 100k Benchmark',
  'perf-100k-ws',
  'team',
  '22222222-2222-4222-8222-222222222222'::uuid
)
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.workspace_memberships (workspace_id, user_id, role)
VALUES (
  '11111111-1111-4111-8111-111111111111'::uuid,
  '22222222-2222-4222-8222-222222222222'::uuid,
  'owner'
)
ON CONFLICT (workspace_id, user_id) DO NOTHING;

INSERT INTO public.services (id, workspace_id, name, exposure, criticality, default_branch)
SELECT
  md5('perf-100k-svc-' || g::text)::uuid,
  '11111111-1111-4111-8111-111111111111'::uuid,
  'perf-service-' || lpad(g::text, 3, '0'),
  (ARRAY['internet_facing_prod', 'internal_prod', 'staging', 'dev'])[1 + (g % 4)],
  (ARRAY['critical', 'high', 'medium', 'low'])[1 + (g % 4)],
  'main'
FROM generate_series(1, 100) AS g
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.findings (
  id,
  workspace_id,
  service_id,
  fingerprint,
  rule_id,
  title,
  file_path,
  start_line,
  severity,
  cve_id,
  cwe_id,
  owasp_category,
  cvss_score,
  epss_score,
  in_kev,
  risk_score,
  risk_tier,
  priority_band,
  triage_status,
  scanner_name,
  category,
  first_seen_at,
  last_seen_at,
  sla_due_at
)
SELECT
  md5('perf-100k-fnd-' || i::text)::uuid,
  '11111111-1111-4111-8111-111111111111'::uuid,
  md5('perf-100k-svc-' || (1 + ((i - 1) % 100))::text)::uuid,
  md5('fp-100k-' || i::text),
  'rule.sec.' || lpad((1 + (i % 50))::text, 3, '0'),
  'Synthetic Security Finding #' || i::text,
  'src/module_' || (1 + (i % 40))::text || '/handler.py',
  1 + (i % 400),
  (ARRAY['critical', 'high', 'medium', 'low'])[1 + (i % 4)],
  CASE WHEN i % 5 = 0 THEN 'CVE-2026-' || lpad((1000 + (i % 8999))::text, 4, '0') ELSE NULL END,
  'CWE-' || (20 + (i % 90))::text,
  'A0' || (1 + (i % 9))::text || ':2021',
  round((2.0 + ((i % 80) * 0.1))::numeric, 2),
  round((((i % 100) * 0.0095))::numeric, 5),
  (i % 200 = 0),
  round((10.0 + ((i % 900) * 0.1))::numeric, 2),
  (ARRAY['critical', 'high', 'medium', 'low'])[1 + (i % 4)],
  (ARRAY['P0_CRITICAL', 'P1_HIGH', 'P2_MEDIUM', 'P3_LOW'])[1 + (i % 4)],
  (ARRAY['open', 'open', 'open', 'in_progress', 'resolved'])[1 + (i % 5)],
  (ARRAY['semgrep', 'trivy', 'gitleaks', 'bandit'])[1 + (i % 4)],
  (ARRAY['sast', 'sca', 'secret', 'iac'])[1 + (i % 4)],
  now() - ((i % 120) || ' days')::interval,
  now() - ((i % 14) || ' days')::interval,
  now() + (((i % 60) - 10) || ' days')::interval
FROM generate_series(1, 100000) AS i
ON CONFLICT (id) DO NOTHING;

COMMIT;

ANALYZE public.services;
ANALYZE public.findings;

SELECT
  (SELECT count(*) FROM public.services WHERE workspace_id = '11111111-1111-4111-8111-111111111111'::uuid) AS services_seeded,
  (SELECT count(*) FROM public.findings WHERE workspace_id = '11111111-1111-4111-8111-111111111111'::uuid) AS findings_seeded;
