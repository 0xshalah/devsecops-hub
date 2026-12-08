# DevSecOps Hub Deployment 10/10 Evidence Pack

**Status:** PASS (8/8 binary gates verified on clean-room clone)
**Baseline Commit (E0):** `f98c74031782d380fad2285345ed0dc872288f48` (`main`)
**Verified Clean-Clone Commit (E5):** `c11fed7f29377c7912e7c5bef8b1b6e4c44c8ccf` (`main`)
**Captured At:** 2026-12-08

## Binary Gate Matrix (Before E0 vs After E5)

| Gate | Before | After | Proof |
|---|---:|---:|---|
| Clean clone with no `.env` | fail | pass | [`clean-clone.log`](./clean-clone.log) vs [`before/compose-no-env.txt`](./before/compose-no-env.txt) |
| Core services healthy | fail | pass | [`compose-ps.txt`](./compose-ps.txt) (`db`, `backend`, `frontend`, `jenkins` healthy; `migrate` Exited 0; no host Postgres port) |
| Jenkins ready, no wizard | fail | pass | [`jenkins-job.json`](./jenkins-job.json) + [`screenshots/jenkins-job.png`](./screenshots/jenkins-job.png) |
| Job exists automatically | fail | pass | [`jenkins-job.json`](./jenkins-job.json) (`GET /job/devsecops-hub-ci/api/json` -> HTTP 200) |
| Pipeline green in container | fail | pass | [`jenkins-build.txt`](./jenkins-build.txt) + [`screenshots/jenkins-build.png`](./screenshots/jenkins-build.png) (`#1 SUCCESS`, `698,839 ms`, `13` artifacts, `305 passed`) |
| App `/status`, `/docs` EN/ID | partial | pass | [`health.txt`](./health.txt) + [`screenshots/app-overview.png`](./screenshots/app-overview.png), [`screenshots/docs-en.png`](./screenshots/docs-en.png), [`screenshots/docs-id.png`](./screenshots/docs-id.png) |
| Cold start <=10 min | unknown | pass (`422.51s` uncached / `39.44s` cached / `16.75s` warm) | [`cold-start.txt`](./cold-start.txt) |
| Production compose untouched | pass | pass | `git diff compose.prod.yml` empty + `backend/tests/test_deploy_guardrails.py` (`3 passed`) |

## Clean-Room Reviewer Flow Verified

Executed inside a fresh `git clone https://github.com/0xshalah/devsecops-hub.git` temporary directory with no `.env`, no `.env.staging`, isolated project name `COMPOSE_PROJECT_NAME=dsh-clean`, and zero manual steps:

```bash
git clone https://github.com/0xshalah/devsecops-hub.git
cd devsecops-hub
docker compose up -d --build
```

> Note on local port override during evidence capture: `docker-compose.yml` defaults Jenkins to host port `8080` (`${JENKINS_PORT:-8080}:8080`), so a clean reviewer machine needs zero environment overrides. On this verification host, a pre-existing Windows Jenkins service already binds `8080`, so the clean-room harness passed `JENKINS_PORT=8088` purely to avoid colliding with the host service.

## Timing Measurements (`cold-start.txt`)

- **Uncached clean-clone cold start:** `422.51s` (`7.04 min`, within the `<= 10 min` target)
- **Cached clean-clone start (`c11fed7`):** `39.44s`
- **Idempotent warm `docker compose up -d --build --wait`:** `16.75s` (within the `<= 3 min` target)
- **Reset from empty DB (`docker compose down -v` then `up -d --wait`):** `22.52s` (`backend=200`, `frontend=200`, `jenkins=200`)

## Containerized Jenkins Build `#1` Summary

- **Job:** `devsecops-hub-ci` (auto-seeded via `ops/jenkins/init.groovy.d/seed-job.groovy`, JCasC via `ops/jenkins/casc.yaml`, zero setup wizard)
- **Repository:** `file:///workspace`
- **Revision:** `c11fed7f29377c7912e7c5bef8b1b6e4c44c8ccf`
- **Result:** `SUCCESS` (`698,839 ms`)
- **Tests:** `305 passed, 0 failed` (`pytest.xml`)
- **Archived Artifacts (13):**
  - `bun-audit.json`, `pip-audit.json`
  - `pytest.xml`
  - `app-sbom.cdx.json`, `provenance.json`, `provenance.sig`, `release-manifest.json`, `signing-public.pem`
  - `sca-node.sarif`, `sca-python.sarif`
  - `semgrep.sarif` (`2.01 MiB`, volume-safe Docker-out-of-Docker)
  - `trivy-sbom.json` (`275.23 KiB`), `trivy.sarif` (`505.13 KiB`, `0 HIGH/CRITICAL`)

## Optional Profiles Verification (Phase E3)

Core `docker compose up -d --build` requires no profiles. Optional profiles were verified independently under isolated project `COMPOSE_PROJECT_NAME=dsh-e3-test`:

- `--profile observability`: Prometheus (`:9090` -> HTTP 200) scraping `backend:8000` + Grafana (`:3001` -> HTTP 200) auto-provisioning `ops/grafana/dashboard.json` via `ops/grafana/provisioning/`.
- `--profile mcp`: `mcp-server` container built and started cleanly with internal `DEVSECOPS_API_URL=http://backend:8000`.
- `--profile dast`: one-shot OWASP ZAP baseline profile targeting `http://frontend:3000/status` (configured as optional on-demand scan).

## Phase E0-E5 Commit & Verification Ledger

| Phase | Commit SHA | Scope | Host Jenkins CI |
|---|---|---|---|
| E0 | `75796a05` | Baseline failure audit (`before/compose-no-env.txt`) and design note | `#129 SUCCESS` |
| E1 | `d72615c2` | Pre-configured Jenkins Docker image (Python 3.12, Node 22, Bun, Docker CLI, JCasC, Groovy seed job) | `#130 SUCCESS` |
| E2 | `1fcb958f` | Volume-safe DooD mounts for Semgrep/Trivy and prod compose guardrails | verified in container (Windows `--load` fixed in E4) |
| E3 | `edc29c6d` | Zero-env root `docker-compose.yml`, idempotent SQL migrations, profiles, `.env.staging.example` | covered in E4 |
| E4 | `66c1efa9` | Linux-container native `Jenkinsfile` (`isUnix()` PATH & buildx `--load`) | `#132 SUCCESS` |
| E4b | `7fcfe6df` | Updated `README.md`, `DEPLOYMENT.md`, EN/ID quickstart docs + bundle | covered in E5 |
| E4c | `14e43c8d`, `c11fed7f` | POSIX-safe `git log --oneline` and direct named-volume detection for Kiri/Docker Desktop/Linux | Containerized `#1 SUCCESS` |
| E5 | current | Clean-room clone proof, console logs, 5 Chrome CDP screenshots, binary gate pack | verified on push |

## Artifact Index

- [`before/compose-no-env.txt`](./before/compose-no-env.txt)
- [`before/design-note.md`](./before/design-note.md)
- [`clean-clone.log`](./clean-clone.log)
- [`compose-ps.txt`](./compose-ps.txt)
- [`health.txt`](./health.txt)
- [`jenkins-job.json`](./jenkins-job.json)
- [`jenkins-build.txt`](./jenkins-build.txt)
- [`cold-start.txt`](./cold-start.txt)
- [`screenshots/app-overview.png`](./screenshots/app-overview.png)
- [`screenshots/docs-en.png`](./screenshots/docs-en.png)
- [`screenshots/docs-id.png`](./screenshots/docs-id.png)
- [`screenshots/jenkins-job.png`](./screenshots/jenkins-job.png)
- [`screenshots/jenkins-build.png`](./screenshots/jenkins-build.png)
