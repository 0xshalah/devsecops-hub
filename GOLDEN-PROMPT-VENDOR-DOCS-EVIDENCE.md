# DevSecOps Hub — VENDOR 10/10 + DOCS 10/10 + EVIDENCE 10/10

**GOLDEN PROMPT — three workstreams, one program.**
**Hand this entire file to the implementation agent. Do not paraphrase it.**
**Spec body is English because it is code-facing; final report in Indonesian.**

---

## 0. MISSION

Close the three remaining gaps, at 10/10, with no partial credit:

1. **Vendor independence** — run the full product with no InsForge account, no external object
   storage, and no internet. InsForge stays as an optional adapter.
2. **`/docs` coverage for the new features** — the CI Builds dashboard and the self-hosted realtime
   layer are shipped but undocumented. They must be first-class bilingual docs pages.
3. **Evidence completeness** — every build number cited anywhere must resolve to a real Jenkins
   build, on a real commit, with result and duration. No `Current commit`, no `Final green CI run`,
   no stale `305` / `1809` / `28`.

Current honest scores:

| Area | Now | Target |
|---|---:|---:|
| Vendor independence | 6/10 | **10/10** |
| `/docs` coverage of new features | 5/10 | **10/10** |
| Evidence completeness (CI numbers) | 8/10 | **10/10** |

A workstream is 10/10 only when **every** row in its scorecard passes with a proof path. Do not
average across workstreams.

---

## 1. VERIFIED CURRENT STATE (2026-12-09)

| Fact | Reality |
|---|---|
| Repo | `C:\Users\Administrator\Projects\devsecops-hub` |
| HEAD at spec time | `2163c24`; re-resolve before starting |
| Working tree | clean, 0 ahead / 0 behind `origin/main` |
| Local tests | **342 passed** (verified `156.95s`) |
| Jenkins | **#152 SUCCESS**, `570,826 ms`, SHA `2163c245ed2b4de453471da402354e293137f048` (= HEAD) |
| i18n | **1917 keys, 0 blocking** |
| Docs | **28 EN / 28 ID**, `docs-audit` strict, 0 errors |
| README audit | 12/12 H2 EN+ID, 134 links, 0 broken |
| Hardcode audit | 838 files scanned, 0 violations |
| `tsc` | 0 |

### 1.1 Vendor: what exists vs what is missing

| Item | State |
|---|---|
| `LocalFilesystemStorageAdapter` | **exists** (`backend/app/services/storage_service.py:161`) |
| `InsforgeStorageAdapter` | exists (`:70`) |
| Factory | `get_storage_adapter()` at `:218`, reads `settings.storage_provider` |
| `STORAGE_PROVIDER` values | `auto \| local \| insforge` — **no `s3`** |
| S3 / MinIO adapter | **missing** |
| Generic OIDC | **missing** (no `OIDC_*` settings, no backend route, only a frontend `NEXT_PUBLIC_OIDC_PROVIDER_ID` that points at InsForge) |
| Runtime frontend config | **missing** (no `GET /api/config`; `NEXT_PUBLIC_*` baked at build) |
| `insforge-server.ts` `getInsforgeConfig()` | **throws** when env is empty (`frontend/src/lib/insforge-server.ts:18-28`) |
| `compose.prod.yml` services | `backend, frontend, mcp, caddy, prometheus, alertmanager, backup` — **no `db`, no `local-db` profile** |
| Caddy | **mandatory**, binds `80:80` / `443:443`, no profile |
| `.env.prod.example` | InsForge-first; no `STORAGE_PROVIDER`, no S3 block |
| Demo defaults | `docker-compose.yml` already `STORAGE_PROVIDER=local`, empty `NEXT_PUBLIC_INSFORGE_*` |
| `docs/evidence/vendor/` | **does not exist** |

### 1.2 Docs: what exists vs what is missing

| Item | State |
|---|---|
| Manifest | `frontend/src/lib/docs/manifest.ts`, 28 entries, groups `core/platform/operations/capstone` |
| Audit | `frontend/scripts/docs-audit.mjs`, strict, requires ≥3 subsections, frontmatter status match, evidence paths must exist, bundle must be current |
| Bundle | `frontend/src/lib/docs/docs-bundle.json`, rebuilt via `node scripts/build-docs-data.mjs` |
| `REQUIRED_SLUGS` | hardcoded 28-slug list in the audit (`docs-audit.mjs:22-51`) |
| `KNOWN_APP_ROUTES` | list at `docs-audit.mjs:53-83`; **does not include `/dashboard/builds`** |
| Mentions of builds/realtime | **none** in `docs/public/en` or `docs/public/id` |
| Docs evidence | `docs/evidence/docs/README.md` still claims 28 pages, 1809 keys, `302 passed`, `#123–#127` |

### 1.3 Evidence: what is stale

| Location | Stale claim |
|---|---|
| `docs/evidence/readme/metrics.json` | `tests_passed: 305`, `i18n_keys: 1809`, `docs_en/id: 28`, `verified_commit: 2237220`, `jenkins_build: 1` |
| `README.md` | `305 passed` (5 places), `1809`, `28 EN / 28 ID` (3 places) |
| `README.id.md` | same values, Indonesian |
| `docs/capstone/architecture.md` | Mermaid label `pytest 305 passed` |
| `docs/evidence/realtime/README.md:48` | R7 row: `Current commit` / `Final green CI run on exact SHA` |
| `docs/evidence/jenkins-dashboard/README.md:31` | B6 row: same placeholders |
| `docs/evidence/docs/README.md` | `28/28`, `1809`, `302 passed`, `#123–#127` |
| `docs/evidence/deployment/README.md` | `305 passed` (historical build #1 — **must be labelled historical, not rewritten**) |

> Rule: **historical snapshots keep their own numbers** and get an explicit
> `historical: true / superseded_by` note. Only *current-state* claims are rewritten.

---

## 2. SCORECARDS (BINARY)

### 2.1 Vendor independence — 10 rows

| # | Row | Pass condition |
|---|---|---|
| V1 | `STORAGE_PROVIDER=s3` | Real S3-compatible round-trip (MinIO) upload/download/delete |
| V2 | Local storage default | Demo/staging ingest → archive → download without InsForge |
| V3 | Provider factory | `auto/local/s3/insforge`; no eager InsForge construction |
| V4 | Generic OIDC | Stub IdP login mints a native `dsh_*` session |
| V5 | Runtime config | `GET /api/config`; one image, two configs, no rebuild |
| V6 | Lazy InsForge | Empty env build/run; no import-time or import-path throw |
| V7 | Prod on-prem DB | `--profile local-db` starts Postgres 16 + migrate |
| V8 | Caddy optional | Base prod stack runs behind an external proxy; no forced 80/443 |
| V9 | Air-gapped run | No internet, no InsForge, no S3: setup/login/ingest/download |
| V10 | Env/docs truth | `.env.prod.example` documents every provider; no InsForge-first default |

### 2.2 Docs coverage — 8 rows

| # | Row | Pass condition |
|---|---|---|
| D1 | Two new pages | `dashboard-builds` + `realtime-events`, EN and ID |
| D2 | Manifest + audit | Both slugs in manifest and `REQUIRED_SLUGS`; `/dashboard/builds` in `KNOWN_APP_ROUTES` |
| D3 | Content depth | ≥4 subsections each, exact commands/endpoints, expected output, failure modes, security notes |
| D4 | EN/ID parity | Identical section count, anchor IDs, table and code-block counts |
| D5 | Bundle fresh | `docs-bundle.json` rebuilt and byte-identical |
| D6 | Counts propagated | Every current-state `28` becomes `30` where it describes the portal |
| D7 | No stale claims | No `TODO/TBD/coming soon`; no em dash in ID; no broken internal link |
| D8 | Discoverability | Linked from `api-sdk`/`ci-policy-gate`/`observability` where relevant; `llms.txt` + `skill.md` include them |

### 2.3 Evidence completeness — 8 rows

| # | Row | Pass condition |
|---|---|---|
| E1 | CI ledger exists | `docs/evidence/ci-ledger.json` + `.md`, append-only, every build cited |
| E2 | Ledger audit | `node scripts/audit-ci-ledger.mjs` exits 0; fails on unknown build, wrong SHA, non-SUCCESS, missing duration |
| E3 | No placeholders | Zero `Current commit`, `Final green CI run`, `TBD` in evidence dirs |
| E4 | Current metrics | `metrics.json` matches HEAD, real build, real test/i18n/docs counts |
| E5 | README sync | `README.md` + `README.id.md` tokens all match `metrics.json` |
| E6 | Architecture sync | `docs/capstone/architecture.md` Mermaid/test counts current |
| E7 | Historical labels | Deployment/docs packs marked historical with `superseded_by`, not silently edited |
| E8 | Audit wired into CI | `audit-ci-ledger.mjs` runs in Jenkins after `readme-audit` |

---

## 3. NON-NEGOTIABLES

1. Do not delete `InsforgeStorageAdapter`. It becomes optional.
2. Do not require a cloud account, paid IdP, or internet for the default path.
3. Do not rewrite historical evidence numbers; label them.
4. Do not invent a build number, duration, or SHA. Read them from the Jenkins API.
5. Do not weaken `docs-audit` (no relaxing `≥3 subsections`, no skipping parity).
6. Do not add pages only in EN. Parity is part of the score.
7. Do not `git add -A`. Stage explicit paths.
8. One phase = one commit; push; run Jenkins on the exact SHA.
9. Do not put secrets, service keys, S3 credentials, or real tokens into evidence.
10. Do not claim 10/10 without `docs-audit`, `readme-audit`, `audit-ci-ledger`, and a green build on
    the cited SHA.

---

## 4. WORKSTREAM V — VENDOR INDEPENDENCE

### V1. S3-compatible adapter

Add `S3StorageAdapter` next to the existing adapters.

Settings (`backend/app/core/config.py`):

```python
storage_provider: str = "auto"          # auto | local | s3 | insforge
storage_local_path: str = "/var/lib/devsecops-hub/storage"
s3_endpoint_url: str = ""              # MinIO/R2/Spaces; empty = AWS
s3_region: str = ""
s3_bucket: str = "sarif-archives"
s3_access_key_id: str = ""
s3_secret_access_key: str = ""
s3_use_path_style: bool = False
```

- Use `boto3` (pinned) through `asyncio.to_thread`, or an equivalent SigV4 client. Do not hand-roll
  signatures.
- Same interface as the other adapters: `upload_bytes`, `download_bytes`, `delete_object`, `health`.
- Credentials never logged, never returned by an API, never in error messages.
- `head_object` for existence; map `NoSuchKey`/404 to `StorageError("not found")` semantics used by
  the governance download route.
- Validate the key builder before upload: no `..`, no leading `/`, no backslash, no control chars.

Factory:

```python
provider == "s3"      -> S3StorageAdapter()
provider == "local"   -> LocalFilesystemStorageAdapter()
provider == "insforge"-> InsforgeStorageAdapter()
provider == "auto"    -> local if storage_local_path set, else insforge (backward compatible)
```

Unknown value → raise at startup with a clear message, not at first request.

### V2. Local adapter verification

Do not assume the existing `LocalFilesystemStorageAdapter` is correct. Verify and add tests for:

- path traversal (`..`, encoded `%2e%2e`, backslash, absolute),
- atomic write (temp + rename), no partial object on crash,
- SHA-256 verified on read,
- restart persistence via a named volume,
- delete + missing-object behaviour.

### V3. Generic OIDC

Backend settings:

```python
oidc_enabled: bool = False
oidc_issuer_url: str = ""
oidc_client_id: str = ""
oidc_client_secret: str = ""
oidc_redirect_uri: str = ""
oidc_scopes: str = "openid email profile"
oidc_allowed_email_domains: str = ""
```

Routes:

```text
GET  /api/v1/auth/oidc/start      -> 302 to IdP with state + nonce + PKCE
GET  /api/v1/auth/oidc/callback   -> verify, map user, mint native dsh_access/dsh_refresh
GET  /api/v1/auth/oidc/status     -> {enabled: bool, label: str}
```

Rules:

- OIDC discovery (`/.well-known/openid-configuration`), no hardcoded endpoints.
- Verify `state`, `nonce`, `iss`, `aud`, `exp`, signature via JWKS.
- PKCE `S256`.
- Allowed-domain check when configured.
- First login creates/attaches a user in the active workspace with a **non-owner** role by default.
- Failure paths return sanitized errors and never leak tokens.
- Stub IdP test: local HTTP server with discovery + JWKS + token endpoint. No live Okta/Keycloak.

Frontend: SSO button appears only when `/api/v1/auth/oidc/status` says enabled. No InsForge coupling.

### V4. Runtime frontend config

`GET /api/config` (Next.js route, same origin, no auth required, public values only):

```json
{
  "appUrl": "http://localhost:3000",
  "oidcEnabled": false,
  "oidcLabel": "Single sign-on",
  "insforgeEnabled": false,
  "storageProvider": "local"
}
```

- `Cache-Control: no-store`.
- Never returns service keys, JWT secrets, DB URLs, S3 secrets.
- Client components read this instead of `NEXT_PUBLIC_*` for optional providers.
- Build args may remain as fallback, but empty build args must produce a working image.
- Test: same image, two different runtime configs, no rebuild.

### V5. Lazy InsForge

`frontend/src/lib/insforge-server.ts`:

- `getInsforgeConfig(): Config | null` — no throw.
- `requireInsforgeConfig(): Config` — throws only for callers that truly need it.
- Every caller handles `null`: auth callback, refresh, dashboard layout, docs layout, OAuth route.
- `hasSessionCookie()` accepts `dsh_access` / `dsh_refresh` (native) and InsForge cookies.
- `bun run build` and the app must run with both `NEXT_PUBLIC_INSFORGE_*` empty.

### V6. Production compose

`compose.prod.yml`:

- Add `db` (Postgres 16) and `migrate` behind `profiles: [local-db]`. Base services must not require
  them.
- Move `caddy` behind `profiles: [caddy]`. Remove unconditional `80:80` / `443:443` from the base run.
- Document the external-proxy override (Nginx/Traefik/ALB/Cloudflare Tunnel) in
  `docs/runbooks/release.md`.
- Keep: no Docker socket, no Jenkins, `read_only`, `no-new-privileges`.
- `docker compose -f compose.prod.yml config` passes for base, `--profile local-db`,
  `--profile caddy`.

### V7. Env examples

Restructure `.env.prod.example` native-first:

```text
DATABASE_URL=...
STORAGE_PROVIDER=local            # local | s3 | insforge
STORAGE_LOCAL_PATH=/var/lib/devsecops-hub/storage
# --- S3 / MinIO (when STORAGE_PROVIDER=s3) ---
S3_ENDPOINT_URL=
S3_REGION=
S3_BUCKET=sarif-archives
S3_ACCESS_KEY_ID=
S3_SECRET_ACCESS_KEY=
S3_USE_PATH_STYLE=false
# --- Optional InsForge (advanced, not required) ---
INSFORGE_URL=
...
```

`docker-compose.yml` and `compose.staging.yml`: keep `local` default and a named storage volume.
`compose.prod.yml`: same env names.

### V8. Air-gapped proof

- Disable outbound network for the app containers (or use a compose network with no default route
  where feasible) and run: setup → login → ingest SARIF → archive → download → restart → download.
- No InsForge, no S3, no internet.
- Capture logs and checksums.

---

## 5. WORKSTREAM D — DOCS FOR THE NEW FEATURES

### D1. Two new pages, both locales

```text
docs/public/en/dashboard-builds.md     docs/public/id/dashboard-builds.md
docs/public/en/realtime-events.md      docs/public/id/realtime-events.md
```

Manifest entries:

```ts
{ slug: 'dashboard-builds', group: 'platform', order: 18, status: 'implemented',
  enSource: 'docs/public/en/dashboard-builds.md',
  idSource: 'docs/public/id/dashboard-builds.md',
  evidence: ['docs/evidence/jenkins-dashboard/README.md',
             'backend/app/routes/ci_builds.py',
             'frontend/src/app/dashboard/builds/page.tsx'],
  lastVerifiedCommit: '<final sha>', showAgentCard: true }

{ slug: 'realtime-events', group: 'operations', order: 9, status: 'implemented',
  enSource: 'docs/public/en/realtime-events.md',
  idSource: 'docs/public/id/realtime-events.md',
  evidence: ['docs/evidence/realtime/README.md',
             'backend/app/routes/realtime.py',
             'frontend/src/components/realtime/realtime-provider.tsx'],
  lastVerifiedCommit: '<final sha>' }
```

(Adjust `order` to stay consistent with existing pages; do not duplicate an order inside a group.)

### D2. Audit wiring

- Add both slugs to `REQUIRED_SLUGS` in `frontend/scripts/docs-audit.mjs`.
- Add `/dashboard/builds` to `KNOWN_APP_ROUTES`.
- Rebuild `docs-bundle.json` with `node scripts/build-docs-data.mjs`.
- If `llms.txt` / `skill.md` are generated from the bundle, regenerate and commit them.

### D3. Page content contract

Each page needs frontmatter (`title`, `shortTitle`, `summary` ≤220 chars, `status: implemented`,
`owner`, `audience`, `lastVerifiedCommit`) and **≥4 subsections**:

`dashboard-builds` (EN):

1. `## Purpose and Audience` — who watches builds, why no Jenkins tab
2. `## Trigger and Track a Build` — Services trigger → `/dashboard/builds/[id]`, queue → `#N`
3. `## Read the Build Detail` — status, stages, console, duration, artifacts
4. `## Stop a Build` — permission, confirmation, `ABORTED`, audit
5. `## Failure Modes and Recovery` — Jenkins down, stop denied, artifact cap, tenant 404
6. `## Security, Tenant Notes, and Related Links`

`realtime-events` (EN):

1. `## Purpose and Audience`
2. `## Transport Model` — outbox → LISTEN/NOTIFY → SSE → polling fallback
3. `## Subscribe and Replay` — `GET /api/v1/events/stream`, `Last-Event-ID`, `?after_sequence=`
4. `## Connection States` — Live / Polling / Offline / Paused, what each means
5. `## Failure Modes and Recovery` — proxy buffering, 429 limit, retention expiry, offline
6. `## Security, Tenant Notes, and Related Links` — cookie auth, no token in query, workspace 404

Every page also needs:

- exact commands or endpoint URLs with expected HTTP status/JSON,
- at least one table,
- at least one code block,
- links to real repo paths that exist,
- Indonesian version with identical section count, anchor IDs, table count, code-block count.

### D4. Propagate the new count

`28 → 30` everywhere the **current** portal is described:

```text
README.md, README.id.md
docs/evidence/readme/metrics.json  (docs_en, docs_id)
docs/evidence/docs/README.md
docs/capstone/architecture.md (if it states a page count)
docs/evidence/realtime/README.md, docs/evidence/jenkins-dashboard/README.md (if cited)
```

Do **not** change historical rows that explicitly describe the 28-page milestone; add
`historical: true` / `superseded_by: 30-page manifest`.

### D5. Cross-links

Add “Related links” entries:

- `ci-policy-gate` → `dashboard-builds`
- `observability` → `realtime-events`
- `api-sdk` → both (endpoints)
- `dashboard-builds` → `realtime-events` (live status)
- `realtime-events` → `dashboard-builds` (build stream)

---

## 6. WORKSTREAM E — EVIDENCE AND CI LEDGER

### E1. Ledger

`docs/evidence/ci-ledger.json`:

```json
{
  "version": 1,
  "updated_at": "2026-12-09T...Z",
  "builds": [
    {
      "build": 152,
      "job": "devsecops-hub-ci",
      "sha": "2163c245ed2b4de453471da402354e293137f048",
      "result": "SUCCESS",
      "duration_ms": 570826,
      "recorded_at": "2026-12-09T...Z",
      "scope": ["realtime", "jenkins-dashboard"],
      "evidence": ["docs/evidence/realtime/README.md"]
    }
  ]
}
```

`docs/evidence/ci-ledger.md`: human table, same data, newest first.

Rules:

- Append-only. Never edit a historical row's build/sha/result.
- Every build number cited in README, docs, or evidence must appear here.
- `sha` must be a real commit (`git cat-file -e <sha>^{commit}`).
- `result` must be `SUCCESS` for any build cited as proof. A FAILURE build may appear only with
  `intent: "negative-control"` and an explicit note.

### E2. Audit script

`scripts/audit-ci-ledger.mjs` must fail when:

- a cited build number is missing from the ledger,
- a ledger SHA does not exist in git,
- a cited build is not `SUCCESS`,
- `duration_ms` is missing or not a positive integer,
- a placeholder token appears in `docs/evidence/**`: `Current commit`, `Final green CI run`,
  `TBD`, `TODO`,
- `metrics.json.verified_build` is absent from the ledger or its SHA differs from
  `metrics.json.verified_commit`,
- README cites a build number not in the ledger.

Wire it into `Jenkinsfile` right after `README audit`, and into the local gate list.

### E3. Metrics source of truth

`docs/evidence/readme/metrics.json` becomes:

```json
{
  "verified_at": "<date>",
  "verified_commit": "<sha whose tree the numbers describe>",
  "verified_build": 152,
  "verified_build_duration_ms": 570826,
  "evidence_commit": "<sha that contains this file>",
  "tests_passed": 342,
  "docs_en": 30,
  "docs_id": 30,
  "i18n_keys": 1917,
  "i18n_blocking": 0,
  ...
}
```

Convention to avoid the commit/CI chicken-and-egg:

1. Freeze code + docs at commit **A**.
2. Run Jenkins on A → build **N** (must be SUCCESS).
3. Write metrics with `verified_commit = A`, `verified_build = N`; write the ledger row.
4. Commit as **B** (docs only) and set `evidence_commit = B`.
5. Run Jenkins on B → build **N+1**. It must also be SUCCESS and is appended to the ledger.
6. `verified_commit` stays A because the *numbers* describe A's tree; B changed only docs.

`readme-audit.mjs` must additionally assert that README contains:

- `${metrics.tests_passed} passed`
- `${metrics.docs_en}` / `${metrics.docs_id}`
- `${metrics.i18n_keys}`
- `#${metrics.verified_build}`
- `verified_commit.slice(0,12)`

### E4. README and architecture sync

Replace every current-state stale token:

```text
305 passed        -> 342 passed
1809             -> 1917
28 EN / 28 ID    -> 30 EN / 30 ID
pytest 305       -> pytest 342   (architecture Mermaid + stage table)
```

Add a “Verified status” row: `CI build #N on <sha12> (SUCCESS, <duration> ms)`.

### E5. Historical labelling

- `docs/evidence/deployment/README.md` (`305 passed`, build `#1`): keep, add
  `historical: true`, `superseded_by: docs/evidence/readme/metrics.json`.
- `docs/evidence/docs/README.md` (`302 passed`, `#123–#127`, 28 pages): keep the D-phase history,
  add a **D6** row for the 30-page manifest with the current build, and mark the old counts
  historical.
- `docs/evidence/realtime/README.md` R7 and `docs/evidence/jenkins-dashboard/README.md` B6: replace
  placeholders with the real build + SHA + duration from the ledger.

---

## 7. PHASES (ONE COMMIT EACH)

### P0 — Baseline (30 min)
Re-run all gates, capture `docs/evidence/final/before/`, grep every stale token, confirm HEAD and
current Jenkins build.
**Exit:** baseline file lists every stale number and every vendor gap with a path.

### P1 — Storage providers (3–4 h)
`S3StorageAdapter`, settings, factory, `.env` docs, MinIO round-trip, local adapter hardening tests.
**Exit:** local and S3 round-trip tests pass; `docker compose` demo still defaults to local.

### P2 — Auth and runtime config (3–4 h)
Generic OIDC with stub IdP, `/api/config`, lazy `insforge-server`, empty-env build.
**Exit:** stub OIDC login mints `dsh_access`; empty-env build + login works.

### P3 — Prod portability (2 h)
`local-db` and `caddy` profiles, external proxy docs, env example rewrite.
**Exit:** three `docker compose config` invocations pass; base stack has no 80/443 binding.

### P4 — Vendor evidence (2 h)
Air-gapped run, S3/MinIO run, two-config runtime proof, screenshots, `docs/evidence/vendor/README.md`.
**Exit:** every V1–V10 row has a proof path.

### P5 — Docs pages (3–4 h)
Two EN + two ID pages, manifest, `REQUIRED_SLUGS`, `KNOWN_APP_ROUTES`, bundle rebuild, cross-links.
**Exit:** `docs-audit` passes with `manifest=30 en=30 id=30 errors=0`.

### P6 — Counts and historical labels (1 h)
Propagate 30 / 342 / 1917, add historical labels, update architecture Mermaid.
**Exit:** zero stale tokens in current-state files.

### P7 — CI ledger and evidence close-out (2 h)
Ledger, audit script, Jenkins stage, metrics, README build row, realtime/Jenkins evidence rows.
**Exit:** `audit-ci-ledger` 0; `readme-audit` 0; placeholders gone.

### P8 — Final green run (1 h)
Run every gate, commit, push, run Jenkins on the exact SHA, append the final build, re-run the
docs-only commit build.
**Exit:** two SUCCESS builds in the ledger; final report.

**No cut order. If you cannot finish a phase, stop and report which scorecard rows are unproven.**

---

## 8. ACCEPTANCE COMMANDS

```bash
cd C:/Users/Administrator/Projects/devsecops-hub/backend
C:/Users/Administrator/Projects/devsecops-hub-dev/venv/Scripts/python.exe -m pytest -q
# >=342 passed, 0 failed
```

```bash
cd C:/Users/Administrator/Projects/devsecops-hub/frontend
bunx tsc --noEmit
bun run lint
node scripts/i18n-audit.mjs          # 1917 keys, 0 blocking
node scripts/docs-audit.mjs          # manifest=30 en=30 id=30 errors=0
node scripts/build-docs-data.mjs     # bundle regenerated
bun run build
```

```bash
cd C:/Users/Administrator/Projects/devsecops-hub
node scripts/readme-audit.mjs        # 0 errors, 30/30, 342, 1917, build #N
node scripts/audit-ci-ledger.mjs     # ci_ledger_ok
node scripts/audit-hardcodes.mjs     # violations=0
node scripts/secret_scan.mjs
```

```bash
# vendor
docker compose -f compose.prod.yml config
docker compose -f compose.prod.yml --profile local-db config
docker compose -f compose.prod.yml --profile caddy config
docker compose -f compose.prod.yml --profile local-db up -d
curl -fsS http://127.0.0.1:8000/api/v1/health/ready

# storage s3 (MinIO)
docker run -d --name minio-test -p 9000:9000 -e MINIO_ROOT_USER=test -e MINIO_ROOT_PASSWORD=testtest123 minio/minio server /data
# STORAGE_PROVIDER=s3 S3_ENDPOINT_URL=http://127.0.0.1:9000 ... then ingest + download + checksum
```

```bash
# empty InsForge build
cd frontend
env -u NEXT_PUBLIC_INSFORGE_URL -u NEXT_PUBLIC_INSFORGE_ANON_KEY bun run build
```

```bash
# real Jenkins proof
curl -s -u "admin:<password>" \
  "http://127.0.0.1:8080/job/devsecops-hub-ci/<N>/api/json?tree=number,result,duration,actions[lastBuiltRevision[SHA1]]"
```

---

## 9. EVIDENCE PACKS

```text
docs/evidence/vendor/
  README.md            (V1..V10 binary table)
  before/ after/
  local-roundtrip.txt
  s3-minio-roundtrip.txt
  oidc-stub-login.txt
  runtime-config-two-images.txt
  compose-profiles.txt
  airgap-run.txt
  screenshots/

docs/evidence/docs/
  README.md            (+ D6 row, 30-page manifest)
  docs-audit.txt       (manifest=30 en=30 id=30 errors=0)
  parity.txt

docs/evidence/final/
  README.md            (three scorecards, all rows → proof)
  before/ after/
  ci-ledger-check.txt
  readme-audit.txt
```

No secrets, keys, cookies, or private URLs in any evidence file.

---

## 10. REPORT-BACK

```text
PHASE: P<0-8> — <title>
COMMIT: <sha>
VENDOR: local=<pass> s3=<pass> oidc=<pass> runtime-config=<pass> local-db=<pass> caddy-optional=<pass> airgap=<pass>
DOCS: manifest=<n> en=<n> id=<n> errors=<n> bundle=<fresh/stale>
EVIDENCE: ledger=<ok/fail> placeholders=<n> metrics_commit=<sha> build=<n>
GATES: pytest=<n> tsc=<0> lint=<0> i18n=<n>/<blocking> docs=<errors> readme=<errors> hardcodes=<violations>
JENKINS: #<n> <SUCCESS/FAILURE> sha=<sha> duration=<ms>
UNPROVEN: <scorecard rows or none>
```

Final answer: state 10/10 only if all 26 scorecard rows have a proof path. Otherwise list the exact
failing rows.

---

## 11. WHAT NOT TO DO

- Do not delete or “temporarily disable” the InsForge adapter.
- Do not add S3 by mocking `boto3` only. Use a real MinIO round-trip.
- Do not claim OIDC support without a stub-IdP end-to-end login.
- Do not leave `getInsforgeConfig()` throwing on an empty env.
- Do not keep Caddy mandatory or bind 80/443 in the base prod stack.
- Do not add docs pages in English only.
- Do not relax `docs-audit` to make parity pass.
- Do not edit historical evidence numbers; label them.
- Do not write `Current commit` or `Final green CI run` anywhere.
- Do not invent a Jenkins build number; query the API and record SHA + duration.
- Do not update README numbers without updating `metrics.json` first.
- Do not `git add -A` after a long verification command.
- Do not claim 10/10 while a placeholder or a stale `305`/`1809`/`28` remains.

**Start with P0. The deliverable is three falsifiable scorecards, not three paragraphs of prose.**
