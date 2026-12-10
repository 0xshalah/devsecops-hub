-- Demo-only records for a fresh local workspace.
-- Run after /setup has created the first owner account.
-- Safe to re-run: it replaces only the three demo builds for devsecops-hub-ci.

DO $$
DECLARE
  ws uuid;
  svc uuid;
  owner_id uuid;
  b_fail uuid;
  b_ok uuid;
  b_abort uuid;
BEGIN
  FOR ws IN SELECT id FROM workspaces LOOP
    b_fail := gen_random_uuid();
    b_ok := gen_random_uuid();
    b_abort := gen_random_uuid();
    INSERT INTO services (
      id, workspace_id, name, repo_url, owner_team, exposure, criticality,
      created_at, updated_at, default_branch
    )
    VALUES (
      gen_random_uuid(), ws, 'devsecops-hub',
      'https://github.com/0xshalah/devsecops-hub',
      'Platform Engineering', 'internal_prod', 'high',
      now() - interval '2 days', now() - interval '2 days', 'main'
    )
    ON CONFLICT (workspace_id, name) DO UPDATE
      SET repo_url = EXCLUDED.repo_url,
          owner_team = EXCLUDED.owner_team,
          exposure = EXCLUDED.exposure,
          criticality = EXCLUDED.criticality,
          updated_at = now()
    RETURNING id INTO svc;

    SELECT user_id INTO owner_id
    FROM workspace_memberships
    WHERE workspace_id = ws AND role = 'owner'
    LIMIT 1;

    DELETE FROM ci_builds
    WHERE workspace_id = ws
      AND job_name = 'devsecops-hub-ci'
      AND build_number IN (119, 120, 121);

    INSERT INTO ci_builds (
      id, workspace_id, service_id, job_name, branch, commit_sha, build_number,
      status, result, duration_ms, estimated_duration_ms, queue_duration_ms,
      started_at, completed_at, stage_json, stage_updated_at, wfapi_available,
      log_bytes, log_truncated, last_polled_at, created_by, triggered_by_email,
      created_at, updated_at
    ) VALUES
    (
      b_fail, ws, svc, 'devsecops-hub-ci', 'main', '2eea23f', 121,
      'failure', 'FAILURE', 41000, 28000, 4000,
      now() - interval '4 minutes', now() - interval '3 minutes 19 seconds',
      '[{"id":"st-1","order":1,"name":"Checkout","status":"success","duration_ms":3000},{"id":"st-2","order":2,"name":"Backend: unit tests","status":"success","duration_ms":6000},{"id":"st-3","order":3,"name":"SAST & Secret scan","status":"failure","duration_ms":5000,"error_message":"High-confidence secret pattern detected"},{"id":"st-4","order":4,"name":"SBOM & Artifact Gate","status":"skipped","duration_ms":0},{"id":"st-5","order":5,"name":"Declarative: Post Actions","status":"skipped","duration_ms":0}]'::jsonb,
      now() - interval '3 minutes 19 seconds', true, 860, false, now(), owner_id, 'demo operator',
      now() - interval '4 minutes', now() - interval '3 minutes 19 seconds'
    ),
    (
      b_ok, ws, svc, 'devsecops-hub-ci', 'main', 'eb5cead', 120,
      'success', 'SUCCESS', 28000, 28000, 5000,
      now() - interval '6 minutes', now() - interval '5 minutes 32 seconds',
      '[{"id":"st-1","order":1,"name":"Checkout","status":"success","duration_ms":4000},{"id":"st-2","order":2,"name":"Backend: unit tests","status":"success","duration_ms":7000},{"id":"st-3","order":3,"name":"SAST & Secret scan","status":"success","duration_ms":7000},{"id":"st-4","order":4,"name":"SBOM & Artifact Gate","status":"success","duration_ms":5000},{"id":"st-5","order":5,"name":"Declarative: Post Actions","status":"success","duration_ms":0}]'::jsonb,
      now() - interval '5 minutes 32 seconds', true, 1860, false, now(), owner_id, 'demo operator',
      now() - interval '6 minutes', now() - interval '5 minutes 32 seconds'
    ),
    (
      b_abort, ws, svc, 'devsecops-hub-ci', 'main', '315952b', 119,
      'aborted', 'ABORTED', 37000, 28000, 10000,
      now() - interval '8 minutes', now() - interval '7 minutes 23 seconds',
      '[{"id":"st-1","order":1,"name":"Checkout","status":"success","duration_ms":12000},{"id":"st-2","order":2,"name":"Backend: unit tests","status":"success","duration_ms":4000},{"id":"st-3","order":3,"name":"SAST & Secret scan","status":"success","duration_ms":4000},{"id":"st-4","order":4,"name":"Docker: build","status":"aborted","duration_ms":4000},{"id":"st-5","order":5,"name":"Declarative: Post Actions","status":"success","duration_ms":0}]'::jsonb,
      now() - interval '7 minutes 23 seconds', true, 440, false, now(), owner_id, 'demo operator',
      now() - interval '8 minutes', now() - interval '7 minutes 23 seconds'
    );

    INSERT INTO ci_build_log_chunks (id, workspace_id, build_id, seq, start_offset, content, created_at)
    VALUES
    (gen_random_uuid(), ws, b_ok, 1, 0,
     '[Pipeline] Start of Pipeline
[Pipeline] { (Checkout)
Cloning repository devsecops-hub at eb5cead
[Pipeline] { (Backend: unit tests)
+ pytest -q
305 passed, 4 skipped in 18.42s
[Pipeline] { (SAST & Secret scan)
+ node scripts/ci/secret_scan.mjs
No high-confidence secrets found.
+ semgrep --config auto --error
0 blocking findings.
[Pipeline] { (SBOM & Artifact Gate)
Generating CycloneDX SBOM and verifying release policy gate.
13 artifacts archived.
Finished: SUCCESS', now() - interval '5 minutes 32 seconds'),
    (gen_random_uuid(), ws, b_fail, 1, 0,
     '[Pipeline] Start of Pipeline
[Pipeline] { (Checkout)
Cloning repository devsecops-hub at 2eea23f
[Pipeline] { (Backend: unit tests)
+ pytest -q
305 passed, 4 skipped in 17.91s
[Pipeline] { (SAST & Secret scan)
+ node scripts/ci/secret_scan.mjs
High-confidence secret pattern detected in tests/fixtures/fake_secret.py
Build stopped before image creation.
Finished: FAILURE', now() - interval '3 minutes 19 seconds');

    INSERT INTO ci_build_artifacts (id, workspace_id, build_id, file_name, relative_path, size_bytes, content_type, created_at)
    VALUES
    (gen_random_uuid(), ws, b_ok, 'pytest.xml', 'pytest.xml', 18432, 'application/xml', now() - interval '5 minutes 32 seconds'),
    (gen_random_uuid(), ws, b_ok, 'semgrep.sarif', 'semgrep.sarif', 25120, 'application/json', now() - interval '5 minutes 32 seconds'),
    (gen_random_uuid(), ws, b_ok, 'trivy.sarif', 'trivy.sarif', 41800, 'application/json', now() - interval '5 minutes 32 seconds'),
    (gen_random_uuid(), ws, b_ok, 'trivy-sbom.json', 'trivy-sbom.json', 102400, 'application/json', now() - interval '5 minutes 32 seconds'),
    (gen_random_uuid(), ws, b_ok, 'sca-python.sarif', 'sca-python.sarif', 18300, 'application/json', now() - interval '5 minutes 32 seconds'),
    (gen_random_uuid(), ws, b_ok, 'sca-node.sarif', 'sca-node.sarif', 21100, 'application/json', now() - interval '5 minutes 32 seconds'),
    (gen_random_uuid(), ws, b_ok, 'pip-audit.json', 'pip-audit.json', 9420, 'application/json', now() - interval '5 minutes 32 seconds'),
    (gen_random_uuid(), ws, b_ok, 'bun-audit.json', 'bun-audit.json', 7310, 'application/json', now() - interval '5 minutes 32 seconds'),
    (gen_random_uuid(), ws, b_ok, 'app-sbom.cdx.json', 'app-sbom.cdx.json', 87400, 'application/json', now() - interval '5 minutes 32 seconds'),
    (gen_random_uuid(), ws, b_ok, 'release-manifest.json', 'release-manifest.json', 3120, 'application/json', now() - interval '5 minutes 32 seconds'),
    (gen_random_uuid(), ws, b_ok, 'provenance.json', 'provenance.json', 2840, 'application/json', now() - interval '5 minutes 32 seconds'),
    (gen_random_uuid(), ws, b_ok, 'provenance.sig', 'provenance.sig', 512, 'application/octet-stream', now() - interval '5 minutes 32 seconds'),
    (gen_random_uuid(), ws, b_ok, 'signing-public.pem', 'signing-public.pem', 451, 'application/x-pem-file', now() - interval '5 minutes 32 seconds');
  END LOOP;
END $$;
