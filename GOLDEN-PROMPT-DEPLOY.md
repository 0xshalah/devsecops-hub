# DevSecOps Hub — DEPLOYMENT 10/10 GOLDEN PROMPT

**Hand this entire file to the implementation agent. Do not paraphrase it.**
**Spec body is English; report back in Indonesian.**

---

## 0. MISSION

Make the repository pass a hostile, zero-setup deployment review from a clean clone:

```bash
git clone https://github.com/0xshalah/devsecops-hub.git
cd devsecops-hub
docker compose up -d --build
```

No host Python, Node, Bun, Jenkins, plugin wizard, job creation, or manual `.env` editing. After the
command, the reviewer must be able to open:

- `http://localhost:3000` — frontend, `/setup`, `/docs` in EN and ID
- `http://localhost:8000/api/v1/status` — backend
- `http://localhost:8080` — Jenkins, logged in, with `devsecops-hub-ci` already registered
- Jenkins job `devsecops-hub-ci` runs pytest, frontend gates, i18n/docs audit, secret scan, Semgrep,
  Docker build, Trivy, and release gates to green

Current honest deployment score: **4/10**. Target: **10/10**, with a clean-room test as proof.

The base stack is defined by the repository, not by this prose:

- `docker-compose.yml` is old: requires `.env`, has no `migrate`, no Jenkins, and uses the old
  `NEXT_PUBLIC_API_URL`.
- `compose.staging.yml` is the current staging source: Postgres 16, `migrate` bootstrap plus all
  `migrations/*.sql`, backend on `:8010`, frontend on `:3010`, but requires `.env.staging` and
  prebuilt `${IMAGE_TAG}` images.
- `compose.prod.yml` is a hardened VPS stack with Caddy, Prometheus, Alertmanager, backup sidecar,
  `.env.prod`, and a missing `./Caddyfile`; do not use it for the demo.
- `ops/jenkins/` does not exist.
- `docs/public/{en,id}` now has 28 documentation pages. Do not break docs-audit.
- `Jenkinsfile` still has Windows assumptions: `PATH_EXTRA` and `bat`/npipe paths. It must run inside
  a Linux Jenkins container.
- `Docker` is available on the host. Semgrep, Trivy, and ZAP are not installed on PATH; the pipeline
  already uses container images for some of them.

---

## 1. DEFINITION OF 10/10 (binary, no adjectives)

### A. One-command from clean clone

On a clean checkout with **no `.env`, no `.env.staging`, no prebuilt images, no host toolchain**:

```bash
docker compose up -d --build
```

must bring up the complete core stack. The command may take up to **10 minutes cold** on this host;
warm restart must be under **3 minutes**. `docker compose ps` must show healthy `db`, completed
`migrate`, healthy `backend`, healthy `frontend`, and running `jenkins`.

### B. No manual Jenkins setup

- No setup wizard.
- Admin user exists with a documented local demo password or a generated password written to a
  readable file/log once.
- All required plugins are baked into the image.
- Job `devsecops-hub-ci` exists automatically and points at the repository `Jenkinsfile`.
- `curl -u admin:<password> http://localhost:8080/job/devsecops-hub-ci/api/json` returns 200.
- Clicking Build Now (or `buildWithParameters`) runs the full pipeline.

### C. Pipeline runs inside Jenkins container

The Jenkins container must be able to:

- Run Python 3.12, Node 22+, Bun, Git, curl.
- Run `docker build`, `docker run` Semgrep, `docker run` Trivy.
- Access the mounted workspace for volume-mounted scanner containers.
- Complete a build with all current stages green on the pushed SHA.

A build that only works on the host Jenkins is **not** 10/10.

### D. Idempotence and reset

- `docker compose up -d --build` twice works without duplicate volumes or broken migrations.
- `docker compose down` keeps data.
- `docker compose down -v` followed by the same up command works from an empty database.
- No manual `createdb`, `psql`, migration, `docker build`, or `docker tag` steps are required.

### E. Security guardrails

- Demo defaults are localhost-only and clearly labeled. Production (`compose.prod.yml`) must not
  inherit the Docker socket or Jenkins demo credentials.
- No secret is committed. `.env*` remains ignored; example files contain placeholders only.
- Jenkins does not run as root if a non-root Docker-group solution works. If the host makes that
  impossible, document the exact reason and keep it demo-only.
- The Docker socket is mounted only in the demo compose, never in `compose.prod.yml`.
- No public port exposes Postgres; DB is internal only.

### F. Documentation and evidence

- README top section contains the three-line quickstart.
- `docs/public/en/quickstart.md` and `docs/public/id/quickstart.md` match the new command and pass
  `docs-audit`.
- `DEPLOYMENT.md` separates local demo from VPS production.
- Real evidence in `docs/evidence/deployment/`: terminal log, `compose ps`, health checks, Jenkins
  job JSON, Jenkins build console, screenshots of app, docs, and Jenkins.
- No fake screenshot, no “tested locally” claim without the clean-clone log.

---

## 2. NON-NEGOTIABLES

1. **Do not delete `compose.prod.yml` or weaken production hardening.** Add a separate demo path.
2. **Do not commit any `.env`, password, token, or key.**
3. **Do not require the reviewer to install anything except Docker + Compose.**
4. **Do not use `container_name` that collides across projects.** Use Compose project names.
5. **Do not expose Postgres on the host.** Use an internal network and a named volume.
6. **Do not break 302 backend tests, 1809 i18n keys/0 blocking, docs-audit, or frontend build.**
7. **One phase = one commit.** Push and run Jenkins on the exact SHA.
8. **No `git add -A` after background builds.** Stage explicit paths.
9. **No real secrets in demo defaults.** A fixed demo password is acceptable only on localhost and
   only if documented; production must not accept it.
10. **Do not claim 10/10 if any stage of the clean-room test is missing.**

---

## 3. WORK PLAN

### Phase E0 — Freeze, measure, and design

- Run baseline: backend pytest, tsc, lint, i18n, docs-audit, build.
- Record current `docker compose` behavior and failure points in `docs/evidence/deployment/before/`.
- Decide port allocation and write it down before coding:
  - `db`: internal `5432`, host **not published**
  - `backend`: `8000:8000`
  - `frontend`: `3000:3000`
  - `jenkins`: `8080:8080`, optional `50000:50000` only if agents are needed
  - observability profile: `9090`, `3001` (optional)
- **Exit:** baseline evidence and a one-page design note.

### Phase E1 — Build the Jenkins image

Create:

```text
ops/jenkins/Dockerfile
ops/jenkins/plugins.txt
ops/jenkins/casc.yaml
ops/jenkins/init.groovy.d/seed-job.groovy
ops/jenkins/README.md
```

Requirements:

- Base `jenkins/jenkins:lts-jdk21` unless the agent proves a better compatible base.
- Install Docker CLI, Python 3.12, Node 22+, Bun, Git, curl, bash. If Debian does not ship Python
  3.12, copy a 3.12 runtime from a `python:3.12-slim` stage or build it; do not silently use 3.11.
- Install plugins via `jenkins-plugin-cli`:
  `workflow-aggregator`, `git`, `junit`, `timestamper`, `configuration-as-code`, `job-dsl`,
  `pipeline-stage-view`, `credentials-binding`, `ws-cleanup`. Add only plugins the Jenkinsfile uses.
- Set `JAVA_OPTS=-Djenkins.install.runSetupWizard=false -Dhudson.plugins.git.GitSCM.ALLOW_LOCAL_CHECKOUT=true`.
- JCasC configures the local admin and system settings. Do not rely on a JCasC `jobs:` block unless
  a test proves the installed plugin supports it; a Groovy seed script is the safe path.
- Seed script is idempotent: if `devsecops-hub-ci` exists, leave it alone. It must create a pipeline
  job whose SCM points at the mounted repository (`file:///workspace` or the chosen path) and whose
  script path is `Jenkinsfile`.
- Add a healthcheck: `curl -fsS http://localhost:8080/login` from inside the container.
- **Exit:** `docker build` succeeds; Jenkins starts; job API returns 200; no wizard.

### Phase E2 — Docker-out-of-Docker that actually works

- Mount the repository into Jenkins at `/workspace` and use a named `jenkins_home`.
- Mount `//var/run/docker.sock` only in the demo service.
- Grant Docker access without assuming a fixed host GID:
  - Preferred: `group_add` with `DOCKER_GID` from `.env`/Compose default, and document how to get
    `stat -c '%g' /var/run/docker.sock` on Linux.
  - Fallback: `user: root` only for the local demo, with a warning in README and a test proving
    production compose has no socket.
- Fix scanner volume paths. Host Docker cannot see a path that only exists inside Jenkins.
  Use one of:
  - `docker run --volumes-from "$HOSTNAME" -w "$WORKSPACE" ...`, or
  - a named workspace volume mounted at the same path in Jenkins and scanner containers.
- `docker build` context is streamed by the client; verify it works. `docker run -v "$PWD:/src"` and
  `docker run -v "$PWD/...:/reports"` are the failure points. Replace every host-path bind mount in
  the Jenkinsfile with a volume-safe form.
- Verify Semgrep and Trivy produce non-empty SARIF inside the Jenkins container.
- **Exit:** a build runs Semgrep, Docker build, Trivy, and archives artifacts inside Jenkins.

### Phase E3 — Rewrite the root all-in-one compose

Replace `docker-compose.yml` with the demo stack, keeping `compose.staging.yml` and
`compose.prod.yml` intact.

Services:

```text
db        postgres:16, named volume, internal only, healthcheck
migrate   postgres:16 or backend image, bootstrap + all migrations, exit 0
backend   build ./backend, internal DB URL, port 8000, healthcheck
frontend  build ./frontend, FASTAPI_BACKEND_URL=http://backend:8000, port 3000, healthcheck
jenkins   build ./ops/jenkins, port 8080, named home, /workspace mount, docker.sock, healthcheck
```

Requirements:

- No `env_file:` requirement on any core service. Use Compose `environment` defaults. `.env` is
  optional, not required.
- Default JWT/HMAC/encryption values are valid for local demo only. Generate/derive safe local
  values in the compose file; no blank secret that makes the app fail.
- `migrate` must use `scripts/staging_bootstrap.sql` plus every `migrations/*.sql` in filename order,
  with a migration ledger so reruns are idempotent.
- Backend `COOKIE_SECURE=false`, DB SSL disabled, local CORS; these are demo-only and must not leak
  into `compose.prod.yml`.
- Frontend build args must have local defaults; no missing `NEXT_PUBLIC_*` build failure.
- No host port for Postgres. No Caddy requirement.
- Add `restart: unless-stopped` and clear healthchecks. Use `depends_on` correctly.
- Profiles:
  - `--profile observability`: Prometheus + Grafana; scrape `backend:8000`; dashboard provisioning
    must actually load `ops/grafana/dashboard.json`.
  - `--profile mcp`: start the existing MCP server if it can be built without external creds.
  - `--profile dast`: a one-shot ZAP baseline against `http://frontend:3000/status` writing to
    `docs/evidence/deployment/zap/`.
  - Core `up` must not require any profile.
- **Exit:** from clean state, core `docker compose up -d --build` is healthy; profiles are tested or
  explicitly documented as optional/blocked.

### Phase E4 — Make Jenkinsfile Linux-container native

- Remove/conditionally apply Windows `PATH_EXTRA`; on Linux use `:` separators, not `;`.
- Ensure `runCmd` chooses `sh` on Unix and `bat` on Windows; no `npipe` path in Linux.
- Ensure `.venv` creation works from the Jenkins Python 3.12.
- Make Semgrep/Trivy commands use the volume-safe paths from E2.
- Keep all existing gates: pytest, SCA, secret scan, docs audit, i18n, frontend build, Semgrep,
  Docker build, Trivy, release artifact.
- Do not make the pipeline depend on a host-installed `bun` or `node` outside the image.
- **Exit:** Jenkins build green inside container; artifacts non-empty.

### Phase E5 — Clean-room proof and documentation

1. Commit and push.
2. Clone into a fresh temp directory (not the working tree), with no `.env`.
3. Run with a unique project name:
   ```bash
   COMPOSE_PROJECT_NAME=dsh-clean docker compose up -d --build
   ```
4. Wait for health; measure cold duration.
5. Verify:
   - `curl -fsS http://127.0.0.1:8000/api/v1/status`
   - `curl -fsS http://127.0.0.1:3000/status`
   - `curl -fsS http://127.0.0.1:3000/docs`
   - `curl -u admin:<password> http://127.0.0.1:8080/job/devsecops-hub-ci/api/json`
6. Trigger the job via API, wait for result, save console and artifacts list.
7. `docker compose down -v`; repeat up once to prove idempotence.
8. Update `README.md`, `DEPLOYMENT.md`, `docs/public/en/quickstart.md`, and
   `docs/public/id/quickstart.md` with the one-command path. Run docs-audit.
9. Save evidence under `docs/evidence/deployment/`.
10. **Exit:** all checks pass; Jenkins # on the clean-clone commit is green.

---

## 4. ACCEPTANCE COMMANDS

Run before every commit:

```bash
cd C:/Users/Administrator/Projects/devsecops-hub/backend
C:/Users/Administrator/Projects/devsecops-hub-dev/venv/Scripts/python.exe -m pytest -q
# >=302 passed, 0 failed
```

```bash
cd C:/Users/Administrator/Projects/devsecops-hub/frontend
bunx tsc --noEmit
bun run lint
node scripts/i18n-audit.mjs
node scripts/docs-audit.mjs
bun run build
# all exit 0, i18n blocking 0, docs audit 0
```

```bash
cd C:/Users/Administrator/Projects/devsecops-hub
node scripts/secret_scan.mjs
git status --short
```

Clean-room proof commands:

```bash
TMP=$(mktemp -d)
git clone https://github.com/0xshalah/devsecops-hub.git "$TMP/devsecops-hub"
cd "$TMP/devsecops-hub"
test ! -f .env && test ! -f .env.staging
START=$(date +%s)
COMPOSE_PROJECT_NAME=dsh-clean docker compose up -d --build
# wait for healthy; poll /health and /status
echo "cold_seconds=$(( $(date +%s) - START ))"
COMPOSE_PROJECT_NAME=dsh-clean docker compose ps
curl -fsS http://127.0.0.1:8000/api/v1/status
curl -fsS http://127.0.0.1:3000/status
curl -fsS http://127.0.0.1:3000/docs
# Jenkins job and build
COMPOSE_PROJECT_NAME=dsh-clean docker compose down -v
```

Every `docker compose` command in the evidence must use the isolated project name; never use the
reviewer’s existing `dsh-pg` volume.

---

## 5. EVIDENCE PACK

Create:

```text
docs/evidence/deployment/
  README.md
  before/
  clean-clone.log
  compose-ps.txt
  health.txt
  jenkins-job.json
  jenkins-build.txt
  cold-start.txt
  screenshots/
    app-overview.png
    docs-en.png
    docs-id.png
    jenkins-job.png
    jenkins-build.png
```

`README.md` must contain a binary table:

| Gate | Before | After | Proof |
|---|---:|---:|---|
| Clean clone with no `.env` | fail | pass | `clean-clone.log` |
| Core services healthy | fail | pass | `compose-ps.txt` |
| Jenkins ready, no wizard | fail | pass | `jenkins-job.json` + screenshot |
| Job exists automatically | fail | pass | API response |
| Pipeline green in container | fail | pass | `jenkins-build.txt` |
| App `/status`, `/docs` EN/ID | partial | pass | screenshots |
| Cold start <=10 min | unknown | measured | `cold-start.txt` |
| Production compose untouched | pass | pass | diff |

No secret, password, cookie, or host-specific private path in the pack. Redact the demo admin
password if it appears.

---

## 6. WHAT NOT TO DO

- Do not make the reviewer install Python, Bun, Node, Jenkins, or plugins.
- Do not require `.env`, `.env.staging`, a prebuilt image, or manual `docker build`.
- Do not put Jenkins or Docker socket in `compose.prod.yml`.
- Do not expose Postgres on a host port.
- Do not use a fixed production password; the demo password must be localhost-only and documented.
- Do not use `container_name` that collides with `dsh-pg`.
- Do not use a host bind mount inside Jenkins for Semgrep/Trivy; the Docker daemon will see the
  wrong path.
- Do not hide a missing profile or a failed stage behind `|| true`.
- Do not claim 10/10 without a clean-clone log, healthy `compose ps`, a real Jenkins build, and
  screenshots.
- Do not modify Wave 4 product features or unrelated docs content.

**Start with E0. The 10/10 proof is the clean clone, not the working tree.**
