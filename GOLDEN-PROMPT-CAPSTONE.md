# DevSecOps Hub — CAPSTONE GOLDEN PROMPT

**Hand this entire file to the implementation agent. Do not paraphrase it into chat.**
**The specification is English because it is code-facing; report back in Indonesian.**

---

## 0. MISSION

Make the project defensible for a semester-7 Cybersecurity Engineering capstone titled
**“Automated DevSecOps CI/CD Pipeline”**.

This is not a request to finish all 12 readiness sectors. It is a focused, evidence-first closure of
five gaps that an examiner will notice. The only acceptable outcome is a **demonstrable pipeline**
that:

1. Blocks an insecure commit.
2. Builds and scans a real container image.
3. Deploys that image to a local staging environment.
4. Runs smoke tests and a real rollback.
5. Produces a real baseline DAST report.

No screenshots of imaginary runs. No fake invoices. No “pipeline green” on a SHA that did not run.

---

## 1. CURRENT STATE (verified 2026-12-08)

| Fact | Value |
|---|---|
| Repo | `C:\Users\Administrator\Projects\devsecops-hub` |
| Local HEAD | `bb46b9fe04e97ea8b4f3d1a54ddb3a88c89f76fd` |
| Origin HEAD | `8cac5f81a4d0b409ac68b000b562ce556d10f5ad` |
| Local vs origin | **ahead 1** (`bb46b9f docs(evidence): record R4 CI build` is not pushed) |
| Backend suite | **302 passed** (S1 mapping test is on disk, uncommitted) |
| Last verified CI | Jenkins **#116 SUCCESS** on `8cac5f8` (R4 feature flags) |
| Docker | **29.9.2** |
| Docker Compose | **v5.6.1** |
| Semgrep / Trivy / ZAP | **not installed on PATH**; use install or container image |
| Frontend lockfile | `frontend/bun.lock` exists; `frontend/package-lock.json` does **not** |
| `frontend/Dockerfile` | uses `npm ci --no-audit --no-fund || npm install`; this is not deterministic |
| `Caddyfile` | **missing**; only `Caddyfile.example` exists |
| `compose.prod.yml` | references `./Caddyfile` and `.env.prod`; do not use it unchanged for staging |
| `.env.prod` | absent in this checkout; never invent or commit one |
| Local Postgres | container `dsh-pg`; it may be stopped |

Uncommitted S1 work that must be preserved:

```text
M  docs/security/threat-model.md
?? backend/tests/test_security_docs_mapping.py
?? docs/evidence/waves/S1.md
?? docs/security/asvs-5-mapping.md
```

Do **not** start with `git add -A`. Do **not** reset the working tree.

---

## 2. NON-NEGOTIABLES

1. **Do not lose S1.** Stage only its four paths, commit, push, and run Jenkins before changing the
   pipeline.
2. **Do not commit secrets.** No `.env.prod`, `.env.staging`, tokens, passwords, cookies, real
   `AKIA...` keys, or private keys. A fake demo secret must be obviously fake and must live only on
   a temporary branch, never `main`.
3. **Do not weaken tests or gates** to make the pipeline green. Fix the code or mark an external
   blocker as BLOCKED.
4. **Do not claim a scan ran if the tool was absent.** Install it, run it in a container, or write
   `BLOCKED` with the exact command and error.
5. **Do not deploy with `compose.prod.yml` unchanged.** It needs `.env.prod` and a missing
   `Caddyfile`. Create a separate staging compose file and an ignored `.env.staging`.
6. **Never destroy `dsh-pg` or its volume.** Use a separate staging database or a new database name.
7. **Use explicit `git add` paths.** One coherent commit per step. Commit messages:
   `feat(ci): …`, `fix(ci): …`, `test(ci): …`, `docs(capstone): …`.
8. **One batch, one push, one Jenkins run.** Report the exact SHA and build number.
9. **No Wave 4 billing/accessibility work.** Do not touch unrelated sectors.

---

## 3. STEP 0 — Preserve S1 and get a clean baseline

Do this first. Do not skip it because the agent “wants to start the pipeline”.

```bash
cd C:/Users/Administrator/Projects/devsecops-hub
git status --short
git diff --check
git add docs/security/threat-model.md \
        backend/tests/test_security_docs_mapping.py \
        docs/security/asvs-5-mapping.md \
        docs/evidence/waves/S1.md
git commit -m "docs(security): add STRIDE threat model and ASVS 5.0 mapping"
git push origin main
```

Then push the already-existing local commit if it is still unpushed:

```bash
git log --oneline origin/main..HEAD
git push origin main
```

Run Jenkins on the resulting HEAD. The S1 evidence says 302 tests; confirm the actual count now.
If S1 fails, fix it before adding new pipeline stages.

**Exit:** `git status` clean, origin contains the commit, Jenkins green on the exact S1 SHA, and
`docs/evidence/waves/S1.md` contains the build number/SHA.

---

## 4. STEP 1 — Add real SAST, container build, and image scanning to Jenkins

The current Jenkins pipeline does not run Semgrep, does not build an image, and does not run Trivy.
The GitHub workflow has those steps, but its job is guarded by `if: vars.DEVSECOPS_HUB_URL != ''`
and Jenkins is the CI actually used here. Do not count a skipped workflow as evidence.

### 4.1 Probe the Jenkins/Docker boundary first

From the Jenkins job, run:

```bat
docker info
```

If Jenkins can access Docker, keep the stages in `Jenkinsfile`. If it cannot, stop and report the
exact error; do not fake a container build. The fallback is a dedicated local runner script whose
console is attached as evidence, but the limitation must be named.

### 4.2 Semgrep stage

Use the existing venv, not the system Python. On Windows:

```bat
.venv\Scripts\python.exe -m pip install semgrep
.venv\Scripts\python.exe -m semgrep scan --config auto --sarif --output backend\build-reports\semgrep.sarif --error backend
```

On Unix, the equivalent uses `.venv/bin/python`. If the Semgrep wheel fails on Windows, use the
official container and record the version:

```bash
docker run --rm -v "$PWD:/src" -w /src returntocorp/semgrep:latest \
  semgrep scan --config auto --sarif --output /src/backend/build-reports/semgrep.sarif --error backend
```

**Rule:** `--error` must make the stage fail on findings. Do not use `|| true` for this stage.
Archive `semgrep.sarif`.

### 4.3 Build the actual container image

Add a stage that builds the backend image with an immutable local tag:

```bash
docker build -t "devsecops-hub-backend:${GIT_SHA}" backend
docker image inspect "devsecops-hub-backend:${GIT_SHA}" --format '{{.Id}}'
```

Optionally build the frontend image too. Do not claim a digest if the build did not run. On Windows
Jenkins, use `bat` and `%GIT_COMMIT%` carefully; resolve the SHA with `git rev-parse HEAD` inside the
stage rather than trusting a stale environment variable.

### 4.4 Trivy stage

Run Trivy against the local image, not against a registry digest you do not have:

```bash
docker run --rm \
  -v "$PWD/backend/build-reports:/reports" \
  -v /var/run/docker.sock:/var/run/docker.sock \
  aquasec/trivy:0.58.1 image \
  --scanners vuln,secret \
  --format sarif \
  --output /reports/trivy.sarif \
  --exit-code 0 \
  "devsecops-hub-backend:${GIT_SHA}"
```

`--exit-code 0` is acceptable only if a separate gate parses the SARIF and fails on
CRITICAL/HIGH. Otherwise use `--exit-code 1` and show the failed stage. Pick one and document it.
Generate a CycloneDX SBOM too:

```bash
docker run --rm ... aquasec/trivy:0.58.1 image \
  --format cyclonedx --output /reports/trivy-sbom.json "devsecops-hub-backend:${GIT_SHA}"
```

### 4.5 CI acceptance

- Semgrep SARIF exists and is archived.
- Trivy SARIF and SBOM exist and are archived.
- The image exists with a real image ID.
- A clean commit is green.
- A deliberately bad commit is red. See Step 2.

Commit and push this stage separately. Do not mix it with S1.

---

## 5. STEP 2 — Prove the gate fails on an insecure branch

Create a **temporary demo branch**, never merge it:

```bash
git switch -c demo/security-gate-red
```

Add an obviously fake secret to a temporary file, for example:

```text
# DEMO ONLY — not a real credential
AWS_ACCESS_KEY_ID=AKIAIOSFODNN7EXAMPLE
```

The existing `scripts/secret_scan.mjs` pattern must match it and fail. Do not use a real key, do not
commit the file to `main`, and delete the branch after capturing evidence.

Run Jenkins on `demo/security-gate-red`. Capture:

- Build number and SHA.
- The failing stage name.
- The scanner output line that identifies the fake secret (redact the value if you prefer, but keep
  the detection evidence).
- A screenshot or console text showing `FAILURE`.

Then return to `main`:

```bash
git switch main
git branch -D demo/security-gate-red
```

**Exit:** one green build on `main` and one red build on the demo branch, both on the same Jenkins
job, with console evidence in `docs/evidence/capstone/`.

If the secret scanner does not catch the fake value, fix the scanner pattern or the test; do not
turn the demo into a fake screenshot.

---

## 6. STEP 3 — Deploy the real image to local staging, smoke it, and roll back

Do not use the local `uvicorn` process as “deployment”. That is development, not CD.

### 6.1 Create a staging compose file

Create `compose.staging.yml` with:

- `db`: `postgres:16`, a named volume, healthcheck.
- `migrate`: `postgres:16`, mounts `./migrations`, applies each `.sql` in filename order after the
  database is healthy, then exits 0.
- `backend`: image `devsecops-hub-backend:${IMAGE_TAG}`, `env_file: .env.staging`, port `8010:8000`,
  `depends_on` db healthy + migrate completed, healthcheck `/health`.
- `frontend`: image `devsecops-hub-frontend:${IMAGE_TAG}`, `FASTAPI_BACKEND_URL=http://backend:8000`,
  port `3010:3000`, depends_on backend healthy.
- No Caddy, no `.env.prod`, no production secrets.

Create `.env.staging` from a non-secret template, and make sure `.gitignore` already covers
`.env.*`. Use a throwaway local database password and local-only keys. Never copy `.env.prod` values.

Before building the frontend image, fix its determinism:

- Add `package-lock.json`, or change the Dockerfile to use `bun install --frozen-lockfile` with a
  bun base image and `bun.lock`.
- Do not leave `npm ci || npm install` as the production path.
- Verify `docker build -t devsecops-hub-frontend:${IMAGE_TAG} frontend` succeeds from a clean
  checkout.

### 6.2 Deploy, smoke, rollback

```bash
export IMAGE_TAG=$(git rev-parse --short HEAD)
docker build -t "devsecops-hub-backend:${IMAGE_TAG}" backend
docker build -t "devsecops-hub-frontend:${IMAGE_TAG}" frontend
docker compose -f compose.staging.yml up -d
docker compose -f compose.staging.yml ps
bash scripts/smoke_test.sh http://127.0.0.1:8010
curl -fsS http://127.0.0.1:3010/status >/dev/null
```

Record logs and screenshots:

```bash
docker compose -f compose.staging.yml logs --no-color > docs/evidence/capstone/staging-deploy.log
docker compose -f compose.staging.yml ps > docs/evidence/capstone/staging-ps.txt
```

Rollback must be real:

1. Record the current image ID for `IMAGE_TAG`.
2. Build or tag the previous known-good image (for example the image built from `8cac5f8`).
3. Set `IMAGE_TAG=<previous>` and `docker compose -f compose.staging.yml up -d`.
4. Run smoke again.
5. Record the measured duration and the previous/current IDs.

If the previous image no longer exists, build it from the previous commit in a temporary worktree.
Do not claim a rollback that only changed a JSON pointer.

**Exit:** staging is reachable, smoke is green, rollback is green, logs are stored, and the running
container was built by this pipeline, not by a manual local uvicorn.

---

## 7. STEP 4 — OWASP ZAP baseline against the live staging app

ZAP is not installed on PATH. Use the official container against the staging frontend `/status`
page (no auth) or the backend status/health route:

```bash
mkdir -p docs/evidence/capstone/zap
docker run --rm \
  -v "$PWD/docs/evidence/capstone/zap:/zap/wrk:rw" \
  ghcr.io/zaproxy/zaproxy:stable \
  zap-baseline.py \
  -t http://host.docker.internal:3010/status \
  -r zap-baseline.html \
  -J zap-baseline.json
```

If Docker cannot reach the host, use the host LAN IP (`ipconfig`, e.g. `192.168.1.5`) and record
which address was used. Do not scan a page that is not running.

Acceptance:

- `zap-baseline.html` and `zap-baseline.json` exist and are non-empty.
- A summary table lists `High`, `Medium`, `Low`, `Informational` counts and the ZAP version.
- Any High finding is fixed or explicitly accepted by the owner in
  `docs/evidence/capstone/zap/SUMMARY.md`.
- A screenshot of the ZAP report is saved.

Do not make ZAP fail the build on informational findings. If you add it to Jenkins, run it as a
post-deploy stage with an explicit threshold and store the report; a baseline scan is evidence, not
a unit test.

---

## 8. STEP 5 — Write the capstone evidence pack

Create:

```text
docs/evidence/capstone/
  README.md
  pipeline-green.txt
  pipeline-red.txt
  pipeline-red.png
  pipeline-green.png
  staging-deploy.log
  staging-ps.txt
  smoke-green.txt
  rollback.txt
  zap/zap-baseline.html
  zap/zap-baseline.json
  zap/SUMMARY.md
```

`README.md` must contain a five-row table:

| # | Claim | Evidence | SHA/build |
|---|---|---|---|
| 1 | Pipeline blocks a secret | red console + failing stage | |
| 2 | SAST/SCA/secret/container scan run | Semgrep/Trivy SARIF + SBOM | |
| 3 | Real image deploys to staging | compose ps + health + screenshot | |
| 4 | Smoke and rollback work | smoke output + rollback log | |
| 5 | DAST baseline exists | ZAP HTML/JSON + summary | |

Also update `docs/runbooks/release.md` with the exact staging and rollback commands and add a short
`docs/capstone/architecture.md` with a pipeline diagram (commit → tests → SAST/SCA/secret → image
build → Trivy → policy gate → staging deploy → smoke → promote/rollback).

No secrets, tokens, cookies, customer data, or fake findings in the evidence pack.

---

## 9. ACCEPTANCE COMMANDS

```bash
cd C:/Users/Administrator/Projects/devsecops-hub/backend
C:/Users/Administrator/Projects/devsecops-hub-dev/venv/Scripts/python.exe -m pytest -q
# expected: >=302 passed, 0 failed
```

```bash
cd C:/Users/Administrator/Projects/devsecops-hub/frontend
bunx tsc --noEmit                 # exit 0
bun run lint                      # exit 0
node scripts/i18n-audit.mjs       # blocking issues: 0
bun run build                     # exit 0
```

```bash
cd C:/Users/Administrator/Projects/devsecops-hub
node scripts/secret_scan.mjs      # secret_scan_ok on clean main
git status --short                 # clean
```

```bash
# After staging is up
bash scripts/smoke_test.sh http://127.0.0.1:8010
curl -fsS http://127.0.0.1:3010/status >/dev/null
```

```bash
# Jenkins proof
# Build number, result, duration, and lastBuiltRevision.SHA1 must match the pushed commit.
```

---

## 10. REPORT-BACK CONTRACT

After each step, report in Indonesian:

```text
STEP: <0-5> — <title>
COMMIT: <sha>
PUSH: <origin/main updated yes/no>
JENKINS: #<n> <SUCCESS/FAILURE> on <sha> (<duration> ms)
COMMAND: <literal command>
RESULT: <literal line count/status>
EVIDENCE: <path>
BLOCKED: <exact missing tool/credential, or none>
```

At the end, give a five-line verdict:

1. What is now demonstrated that was not before.
2. What is still only local or simulated.
3. Which external inputs are missing.
4. The exact SHA/build an examiner can inspect.
5. Any claim that should not be made in the thesis.

---

## 11. WHAT NOT TO DO

- Do not implement Wave 4 billing/accessibility or unrelated readiness sectors.
- Do not use `compose.prod.yml` with a fabricated `.env.prod`.
- Do not deploy by starting `uvicorn` on the host and calling it CD.
- Do not scan a non-running URL or paste a ZAP report you did not generate.
- Do not hide a failing scan with `|| true`.
- Do not commit `.env.*`, keys, tokens, or a demo secret on `main`.
- Do not force-push, reset `main`, or delete `dsh-pg`.
- Do not claim “all five done” unless every evidence file exists and the Jenkins build matches the
  pushed SHA.

**Start with Step 0. Preserve S1 before touching the pipeline.**
