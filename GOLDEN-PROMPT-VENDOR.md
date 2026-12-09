# DevSecOps Hub — VENDOR-INDEPENDENCE 10/10 GOLDEN PROMPT

**Hand this entire file to the implementation agent. Do not paraphrase it.**
**Spec body is English because it is code-facing; final report in Indonesian.**

---

## 0. MISSION

Make the repository genuinely **vendor-agnostic**: an operator can run the core product, local
authentication, object storage, CI/CD, MCP, and observability with **no InsForge account, no
InsForge URL, and no internet access**. InsForge must remain an optional adapter, not a hidden
runtime requirement.

Current honest score: **7.5/10**. Target: **10/10**, with a binary evidence pack and a clean-room
air-gapped test.

The target is not “the app starts.” The target is:

1. `docker compose up -d --build` works with `NEXT_PUBLIC_INSFORGE_URL` empty.
2. `/setup`, local login, dashboard, docs, and MFA work without InsForge.
3. SARIF archives upload, download, retention-delete, and backup/restore through a local filesystem
   or S3-compatible backend.
4. Scan-run and notification updates still work without InsForge realtime, via polling/SSE.
5. The same frontend image can point at a different backend/IdP/storage by changing runtime config,
   not rebuilding.
6. `compose.prod.yml` can run with an internal DB and an external reverse proxy, or with Caddy, as
   separate profiles.
7. Jenkins contains no project-specific InsForge URL and no host-specific Windows path.
8. A grep-based audit proves no default path requires InsForge.

---

## 1. VERIFIED CURRENT STATE (2026-12-09)

| Fact | Reality |
|---|---|
| Repo | `C:\Users\Administrator\Projects\devsecops-hub` |
| Branch / HEAD | `main`, `8950b72` (resolve HEAD before starting) |
| Tests | **305 passed** |
| Frontend | Next.js 16, Bun 1.4.5, Node 26.13.1 |
| i18n | **1809 keys, 0 blocking** |
| Docs | **28 EN / 28 ID**, docs-audit 0 |
| Local auth | Native `/setup`, `/login`, `/register`, JWT, HttpOnly refresh, TOTP MFA exists |
| Storage | `get_storage_adapter()` always returns `InsforgeStorageAdapter` |
| Storage tests | fake adapter override exists in `test_sarif_storage_retention.py`, `test_security_asvs.py` |
| Frontend InsForge | `frontend/src/lib/insforge.ts` throws at import if env missing |
| Frontend server auth | `frontend/src/lib/insforge-server.ts` throws if env missing; dashboard guard uses InsForge cookie names |
| OAuth | `frontend/src/app/api/auth/oauth/route.ts` uses `@insforge/sdk/ssr` |
| Realtime | `use-scan-runs-realtime.ts` and `use-notifications-realtime.ts` require `insforge.realtime` |
| Frontend image | Dockerfile still sets `placeholder.insforge.invalid` / `placeholder-anon-key` build args |
| Compose | `docker-compose.yml` local demo, `compose.staging.yml` staging, `compose.prod.yml` hardened VPS with required Caddy and external DB |
| Jenkins | `Jenkinsfile` has a project-specific `u5svqww4.ap-southeast.insforge.app` URL and Windows-specific `PATH_EXTRA` / `npipe` remnants |
| Deployment | Clean-room one-command core stack is proven; see `docs/evidence/deployment/` |
| Capstone evidence | `docs/evidence/capstone/` is complete |

Do not regress the deployment one-command proof, the README 10/10, the docs 10/10, the capstone
pipeline evidence, or the 305-test baseline.

---

## 2. DEFINITION OF 10/10

### A. Storage is pluggable

- `STORAGE_PROVIDER=local|s3|insforge`, default **local** in demo/staging.
- `LocalFilesystemStorageAdapter` writes under `STORAGE_LOCAL_PATH` with:
  - bucket/key path containment, traversal rejection (`..`, absolute paths, encoded separators);
  - atomic temp-file write + rename;
  - SHA-256 verification on read;
  - delete and 404 semantics;
  - no symlink escape.
- `S3StorageAdapter` works with AWS S3, MinIO, Cloudflare R2, DigitalOcean Spaces:
  - `S3_ENDPOINT_URL`, `S3_REGION`, `S3_BUCKET`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`,
    `S3_USE_PATH_STYLE`;
  - upload/download/delete/head;
  - path traversal guard at the key builder;
  - no credentials logged.
- `InsforgeStorageAdapter` remains, lazy, and is never constructed on the local/S3 path.
- `get_storage_adapter()` is a factory based on settings, not a hardcoded class.
- Ingest, governance download, retention cleanup, backup, and restore use the same interface.
- Local storage persists across container restart through a named volume.
- S3 is tested against a real local MinIO container or an S3-compatible stub, not just mocked
  `boto3` calls.

### B. Frontend no longer requires InsForge

- `insforge.ts` exports a lazy `getInsforgeBrowserClient(): Client | null`; no import-time throw.
- `insforge-server.ts` returns `null`/`getInsforgeConfig(): Config | null`; callers handle absence.
- Every call site is updated: login/register server actions, OAuth route, refresh route, backend
  proxy, auth callback, dashboard layout, docs layout, page guards, realtime hooks.
- `hasSessionCookie()` accepts either an InsForge session cookie or the native `dsh_access` /
  `dsh_refresh` cookies. A local `/setup` + login session must not redirect to `/login`.
- The frontend builds and starts with `NEXT_PUBLIC_INSFORGE_URL` and
  `NEXT_PUBLIC_INSFORGE_ANON_KEY` empty. No `placeholder.insforge.invalid` is needed.
- `/setup`, `/login`, `/dashboard/overview`, `/docs`, `/status` are browser-smoked with no InsForge
  env and no internet.
- If InsForge is configured, the optional path still works; tests must not require live InsForge.

### C. Realtime has a local fallback

- When no InsForge client exists, scan-run updates use a bounded polling loop against the FastAPI
  list endpoint (or an SSE endpoint) with `updated_after`/`since`, backoff, visibility pause, and
  cleanup.
- Notification updates use the same strategy against the existing notification endpoint.
- The UI status becomes `live` for local mode only when a poll succeeds; it must not sit forever
  on “reconnecting”.
- No polling storm: interval >= 5s, exponential backoff on failure, stop on unmount.
- A local test proves a new scan run appears via the fallback without `insforge.realtime`.

### D. Generic OIDC is an adapter, not InsForge

- Add `OIDC_ISSUER_URL`, `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET`, `OIDC_REDIRECT_URI`,
  `OIDC_SCOPES`, optional `OIDC_ALLOWED_EMAIL_DOMAINS`.
- Use OIDC discovery and authorization-code + PKCE; validate `state`, `nonce`, issuer, audience,
  expiry, and email.
- The backend issues the same native session/JWT as local login.
- The frontend login page shows SSO only when runtime config says it is enabled.
- Test with a local stub IdP or a captured discovery document; do not require live Okta/Keycloak.
- Generic OIDC is **mandatory** for 10/10: a stub-IdP login must reach a native session. Do not
  substitute “local auth is enough” for this gate.

### E. Runtime frontend config

- Add `GET /api/config` (same origin, no secret) returning only public runtime values:
  `appUrl`, `insforgeUrl?`, `insforgeAnonKey?`, `oidcEnabled`, `oidcProviderLabel?`,
  `storageProvider?` if needed by UI.
- Client components read this config instead of build-time `NEXT_PUBLIC_*` for optional providers.
- One frontend image works against two different runtime configs without rebuild.
- The config endpoint has `Cache-Control: no-store` and never returns a service key, JWT secret, DB
  URL, or S3 secret.
- Build args may remain for backwards compatibility, but they must not be required.

### F. Compose portability

- `docker-compose.yml` and `compose.staging.yml` default `STORAGE_PROVIDER=local`, mount a named
  storage volume, and work with no InsForge env.
- `compose.prod.yml`:
  - `--profile local-db` starts an internal Postgres 16 + migrate path; base services must not
    require an external DB.
  - Caddy is a `caddy` profile, not a mandatory base service. An operator with Nginx/Traefik/ALB can
    run without Caddy and without host port 80/443.
  - A documented external-proxy override exists; no accidental double TLS.
  - Production never mounts the Docker socket or Jenkins.
  - `docker compose -f compose.prod.yml config` passes.
- `.env.example`/`.env.staging.example` document all provider choices; no real secrets.

### G. Jenkins portability

- Remove the hardcoded `https://u5svqww4.ap-southeast.insforge.app` from `Jenkinsfile`; use a
  parameter/default empty and inject only when configured.
- Remove hardcoded `C:/Users/Administrator/...` and `npipe:////./pipe/kiri` defaults. `PATH_EXTRA`
  is optional and platform-aware; `DOCKER_HOST` is detected/overridden, not guessed.
- Jenkins build still runs on both the containerized Jenkins and the existing host Jenkins.
- `NEXT_PUBLIC_INSFORGE_*` empty must not break the frontend build stage.
- `grep` audit finds no project-specific InsForge URL or host-specific path in Jenkinsfile.

### H. Documentation and evidence

- README has a “Deployment flexibility / vendor independence” table.
- EN/ID quickstart and deployment docs explain local vs S3 vs InsForge, no-InsForge setup, and
  production profiles.
- `docs/evidence/vendor/README.md` contains binary proof for:
  local-only, S3/MinIO, no-InsForge frontend, runtime config, polling fallback, prod profiles,
  Jenkins hardcode audit.
- All evidence commands are literal; no screenshot of a run that did not happen.

---

## 3. NON-NEGOTIABLES

1. Do not delete the InsForge adapter or its optional support; make it optional, not hostile.
2. Do not require a new cloud account, paid IdP, or internet access for the default path.
3. Do not weaken 305 tests, docs-audit 28/28, 1809 i18n keys/0, or the deployment 8/8 clean-room
   proof.
4. Do not put secrets, S3 keys, InsForge service keys, or real tokens in compose defaults or tests.
5. Do not change public API response shapes unless a test proves the caller is updated.
6. Do not use a global monkeypatch as the only fix; the real factory and call sites must be lazy.
7. One phase = one commit; push; run Jenkins on the exact SHA.
8. Do not touch unrelated Wave 4 product features.
9. Do not claim 10/10 if the air-gapped test, S3 test, or no-InsForge browser smoke fails.
10. Do not destroy `dsh-pg` or any user volume.

---

## 4. WORK PLAN

### V0 — Baseline and dependency inventory

- Run backend/frontend/docs/README gates and save baseline under `docs/evidence/vendor/before/`.
- Grep all InsForge imports, envs, Dockerfile args, compose assumptions, Jenkins hardcodes.
- Write a dependency matrix and a rollback note.
- **Exit:** baseline evidence; no behavior change.

### V1 — Storage abstraction

- Add `StorageProvider` protocol and adapters in `backend/app/services/storage_service.py` (or a new
  `storage/` package if it stays small):
  `LocalFilesystemStorageAdapter`, `S3StorageAdapter`, `InsforgeStorageAdapter`.
- Add settings and `.env.example` fields.
- Default local in demo/staging; factory chooses; no eager InsForge construction.
- Update `archive_sarif_for_run`, governance download, retention cleanup, `scripts/backup_storage.py`,
  `scripts/restore_storage.py`.
- Add tests for upload/download/delete, traversal, missing object, checksum, restart persistence,
  and S3 via MinIO.
- **Exit:** SARIF ingest → local archive → download works with no InsForge; S3 round-trip works.

### V2 — Frontend optional InsForge

- Make browser/server clients lazy and nullable.
- Update auth server actions, OAuth, refresh, callback, backend proxy, dashboard/docs/page guards.
- Make `hasSessionCookie` accept native cookies.
- Remove placeholder build args from `frontend/Dockerfile`; empty env build works.
- **Exit:** `NEXT_PUBLIC_INSFORGE_URL=""` build + `/setup` + login + dashboard + docs works in a
  browser; no import-time error.

### V3 — Realtime fallback

- Add a small local polling/SSE strategy for scan runs and notifications.
- Handle visibility, cleanup, backoff, and status transitions.
- Add a test or browser proof that a new scan run appears without InsForge.
- **Exit:** no “reconnecting forever” when InsForge is absent.

### V4 — Runtime config and OIDC

- Add `/api/config` and a client config provider.
- Replace optional `NEXT_PUBLIC_*` reads with runtime config; keep build defaults only as fallback.
- Add generic OIDC backend/frontend adapter with stub IdP tests. This is a required 10/10 gate, not
  a nice-to-have; a stub login must mint a native session.
- **Exit:** one image with two runtime configs; local SSO disabled unless configured; stub IdP login
  works end to end.

### V5 — Compose portability

- Add local-db and caddy profiles to `compose.prod.yml`; base services do not require Caddy or an
  external DB.
- Add external proxy override documentation.
- Add storage volume/provider env to all compose files.
- **Exit:** `config` passes; local profile starts; no socket/Jenkins in prod.

### V6 — Jenkins cleanup

- Remove project-specific InsForge URL and Windows path defaults.
- Make `PATH_EXTRA`/`DOCKER_HOST` optional and platform-aware.
- Run a build with empty InsForge env.
- **Exit:** Jenkins green; grep audit clean.

### V7 — Air-gapped and evidence proof

- Block external network or run with no InsForge/S3/IdP credentials.
- Clean-room `docker compose up`, create owner, run local login, ingest SARIF, download archive,
  restart container, confirm persistence.
- Test S3/MinIO separately.
- Browser screenshot docs EN/ID and dashboard with no InsForge.
- Save evidence.
- **Exit:** all binary gates pass.

---

## 5. ACCEPTANCE COMMANDS

```bash
cd C:/Users/Administrator/Projects/devsecops-hub/backend
C:/Users/Administrator/Projects/devsecops-hub-dev/venv/Scripts/python.exe -m pytest -q
# >=305 passed, 0 failed
```

```bash
cd C:/Users/Administrator/Projects/devsecops-hub/frontend
bunx tsc --noEmit
bun run lint
node scripts/i18n-audit.mjs
node scripts/docs-audit.mjs
bun run build
# all exit 0; i18n 0 blocking; docs 28/28, 0 errors
```

```bash
cd C:/Users/Administrator/Projects/devsecops-hub
node scripts/readme-audit.mjs
node scripts/secret_scan.mjs
```

No-InsForge proof:

```bash
cd C:/Users/Administrator/Projects/devsecops-hub/frontend
env -u NEXT_PUBLIC_INSFORGE_URL -u NEXT_PUBLIC_INSFORGE_ANON_KEY bun run build
# start the app with both vars empty; /setup, /login, /dashboard, /docs, /status must work
```

Storage proof:

```bash
# local: ingest SARIF, download archive, restart backend, download again
# s3: run MinIO, set STORAGE_PROVIDER=s3 and endpoint, repeat round-trip
```

Grep proof:

```bash
grep -R "u5svqww4\.ap-southeast\.insforge\.app\|placeholder\.insforge\.invalid" \
  Jenkinsfile frontend/Dockerfile docker-compose.yml compose.staging.yml compose.prod.yml
# must be empty
```

Compose proof:

```bash
docker compose -f compose.prod.yml config
docker compose -f compose.prod.yml --profile local-db config
docker compose -f compose.prod.yml --profile caddy config
```

---

## 6. EVIDENCE PACK

```text
docs/evidence/vendor/
  README.md
  before/
  storage-local/
  storage-s3/
  no-insforge/
  runtime-config/
  realtime-fallback/
  compose-profiles/
  jenkins-grep.txt
  screenshots/
```

`README.md` must contain a binary table:

| Gate | Before | After | Proof |
|---|---:|---:|---|
| Local storage default | fail | pass | ingest/download log |
| S3/MinIO round-trip | fail | pass | logs |
| Frontend build without InsForge env | fail | pass | build log |
| Local login/dashboard without InsForge | fail | pass | screenshots |
| Realtime fallback | fail | pass | screenshot/log |
| Runtime config, one image | fail | pass | two config runs |
| Generic OIDC stub login | fail | pass | stub IdP log + native session |
| Prod local-db profile | fail | pass | compose config/ps |
| Caddy optional | fail | pass | compose config without Caddy |
| Jenkins hardcode grep | fail | pass | `jenkins-grep.txt` |
| Docs/Docs audit | pass | pass | docs-audit |

No credential, token, private URL, or host-specific path in evidence.

---

## 7. REPORT-BACK CONTRACT

```text
PHASE: V<0-7> — <title>
COMMIT: <sha>
STORAGE: local=<pass/fail> s3=<pass/fail> insforge=<optional pass>
FRONTEND: no-insforge-build=<pass> local-login=<pass> docs=<pass>
REALTIME: fallback=<pass/fail>
RUNTIME: one-image-two-configs=<pass/fail>
COMPOSE: local-db=<pass> caddy-optional=<pass>
JENKINS: #<n> <SUCCESS/FAILURE> on <sha> (<duration> ms)
AUDITS: pytest <passed>; docs <errors>; i18n <blocking>; readme <errors>
GREP: <clean/fail>
BLOCKED: <exact missing external input, or none>
```

---

## 8. WHAT NOT TO DO

- Do not delete InsForge support; keep it optional.
- Do not add a fake S3 test that only mocks a client method.
- Do not leave a “reconnecting” UI when no InsForge exists.
- Do not require `NEXT_PUBLIC_INSFORGE_URL` in the Docker build.
- Do not put `placeholder.insforge.invalid` back into the Dockerfile.
- Do not make generic OIDC a claim without a stub test.
- Do not require Caddy, external Postgres, or host port 80/443 for the production base stack.
- Do not add a Docker socket to `compose.prod.yml`.
- Do not commit `.env`, S3 keys, service keys, or real issuer secrets.
- Do not claim 10/10 without the air-gapped test and the grep proof.

**Start with V0. The target is zero mandatory InsForge dependency, not fewer error messages.**
