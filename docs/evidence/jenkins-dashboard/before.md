# Phase B0 Baseline Audit (Before Jenkins Dashboard Experience)

**Baseline Commit:** `73930a0d71b529038dca37ccc6d60e27a9282c0f` (`main`)
**Captured At:** 2026-12-09

## Baseline Gaps Verified

- **No `ci_builds` table:** `CIBuildTrigger` only records trigger attempts, queue URL, and trigger status (`queued`/`failed`/`unknown`). There is no build number (`#N`), stage timeline JSON, console log chunks, artifact catalog, or server-side poller.
- **No dashboard build routes:** Only `POST /api/v1/ci/trigger`, `GET /api/v1/ci/triggers`, and `GET /api/v1/ci/targets` exist.
- **No `/dashboard/builds` UI:** `/dashboard/runs` redirects to `/dashboard/scan-runs`. Operators must open `http://localhost:8080` to inspect build `#N`, live stages, console logs, stop controls, or archived artifacts.
- **No `scan_runs.ci_build_id` linkage:** `scripts/ci/push-sca.mjs` and `Jenkinsfile` do not pass `BUILD_NUMBER` as `external_run_id` to correlate SARIF scan runs back to the triggering Jenkins build.
- **Next.js BFF proxy buffers responses:** `frontend/src/app/api/backend/[...path]/route.ts` uses `await upstream.arrayBuffer()`, which buffers SSE and large artifact streams.

## Baseline Fixtures & Contract Probed

- Real Jenkins `#140` (`devsecops-hub-ci`) `api/json` captured (`13` archived artifacts: `pytest.xml`, `semgrep.sarif`, `trivy.sarif`, `trivy-sbom.json`, `sca-python.sarif`, `sca-node.sarif`, `pip-audit.json`, `bun-audit.json`, `app-sbom.cdx.json`, `release-manifest.json`, `provenance.json`, `provenance.sig`, `signing-public.pem`).
- Real `logText/progressiveText?start=0` captured (`X-Text-Size=254347`).
- Note: Host Windows Jenkins (`127.0.0.1:8080`) does not install `pipeline-stage-view` (`wfapi/describe` returns HTTP 404), whereas the repo containerized Jenkins image (`ops/jenkins/plugins.txt`) installs `pipeline-stage-view`. The backend/UI will therefore handle both live `wfapi/describe` stages and graceful "stage view unavailable" warnings without fabricating fake stages.
- Sanitized fixtures committed under `backend/tests/fixtures/jenkins/` and validated by `backend/tests/test_jenkins_fixtures.py`.
