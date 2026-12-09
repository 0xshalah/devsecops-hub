# Phase P0 Baseline Audit (Vendor + Docs + Evidence)

- **Audit timestamp**: 2026-12-10
- **Starting git HEAD**: `afcb1f4501857ff2aaf8efeb6d889eaa9b2ef277` (`main`, clean working tree, synced with `origin/main`)
- **Latest verified Jenkins build before P0**: `#152 SUCCESS` (`570,826 ms`) on `2163c245ed2b4de453471da402354e293137f048`

## Baseline Gate Snapshot

| Gate | Command | Result |
|---|---|---|
| Backend tests | `pytest -q` | `342 passed, 0 failed` |
| Frontend typecheck | `bunx tsc --noEmit` | `0` errors |
| Frontend lint | `bun run lint` | `0` errors (`17` non-blocking warnings) |
| i18n audit | `node scripts/i18n-audit.mjs` | `1,917` keys, `0` blocking |
| Docs audit | `node scripts/docs-audit.mjs` | `manifest=28 en=28 id=28 errors=0` |
| README audit | `node scripts/readme-audit.mjs` | `12/12` H2 EN+ID, `134` links, `0` errors |
| Hardcode audit | `node scripts/audit-hardcodes.mjs` | `scanned=838 violations=0` |
| Secret scan | `node scripts/secret_scan.mjs` | `secret_scan_ok` |

## Workstream V Gaps (Vendor Independence: 6/10 at P0)

| Row | Gap | Exact File Path |
|---|---|---|
| V1 | `S3StorageAdapter` missing; `STORAGE_PROVIDER` only accepts `auto`, `local`, `insforge` | `backend/app/services/storage_service.py:218-231`, `backend/app/core/config.py:44` |
| V2 | `LocalFilesystemStorageAdapter` lacks atomic temp-rename write, read-time SHA-256 verification, and dedicated traversal/crash/volume tests | `backend/app/services/storage_service.py:161-208` |
| V3 | `get_storage_adapter()` eagerly constructs `InsforgeStorageAdapter()` in `auto` mode and does not fail fast on unknown `STORAGE_PROVIDER` values | `backend/app/services/storage_service.py:218-231` |
| V4 | No generic OIDC settings or backend routes (`/api/v1/auth/oidc/{start,callback,status}`); SSO assumes InsForge | `backend/app/core/config.py`, `backend/app/routes/auth.py` |
| V5 | No `GET /api/config` runtime config endpoint in Next.js; optional provider flags rely on build-time `NEXT_PUBLIC_*` | `frontend/src/app/api/` (missing `config/route.ts`) |
| V6 | `getInsforgeConfig()` throws unconditionally when `NEXT_PUBLIC_INSFORGE_*` are unset | `frontend/src/lib/insforge-server.ts:18-29` |
| V7 | `compose.prod.yml` has no `db` or `migrate` services under a `local-db` profile | `compose.prod.yml:1-173` |
| V8 | `compose.prod.yml` makes `caddy` mandatory and unconditionally binds host ports `80:80` and `443:443` | `compose.prod.yml:85-104` |
| V9 | No air-gapped end-to-end execution evidence (`docs/evidence/vendor/` did not exist prior to P0) | `docs/evidence/vendor/` |
| V10 | `.env.prod.example` is InsForge-first and lacks `STORAGE_PROVIDER`, `STORAGE_LOCAL_PATH`, S3, and OIDC sections | `.env.prod.example` |

## Workstream D Gaps (Docs Coverage: 5/10 at P0)

| Row | Gap | Exact File Path |
|---|---|---|
| D1 | Missing bilingual pages for `dashboard-builds` and `realtime-events` | `docs/public/en/`, `docs/public/id/` |
| D2 | `manifest.ts` and `REQUIRED_SLUGS` list only 28 pages; `KNOWN_APP_ROUTES` omits `/dashboard/builds` | `frontend/src/lib/docs/manifest.ts`, `frontend/scripts/docs-audit.mjs:22-83` |
| D6 | Current-state portal descriptions still state `28` pages instead of `30` | `README.md:12,156,193`, `README.id.md:12,156,193`, `docs/evidence/readme/metrics.json:5-6` |
| D8 | `ci-policy-gate`, `observability`, `api-sdk` do not cross-link to the two new feature guides | `docs/public/{en,id}/{ci-policy-gate,observability,api-sdk}.md` |

## Workstream E Gaps (Evidence & CI Ledger: 8/10 at P0)

| Row | Stale Token or Missing Artifact | Exact File Path |
|---|---|---|
| E1 | Append-only `ci-ledger.json` and `ci-ledger.md` do not exist | `docs/evidence/ci-ledger.json` (missing) |
| E2 | `scripts/audit-ci-ledger.mjs` does not exist and is not wired into `Jenkinsfile` | `scripts/audit-ci-ledger.mjs` (missing), `Jenkinsfile` |
| E3 | Unresolved commit/CI placeholder cells in phase ledger rows B6 and R7 | `docs/evidence/jenkins-dashboard/README.md:31`, `docs/evidence/realtime/README.md:48` |
| E4 | Stale `tests_passed: 305`, `docs_en: 28`, `docs_id: 28`, `i18n_keys: 1809`, `verified_commit: 2237220` | `docs/evidence/readme/metrics.json:1-15` |
| E5 | Stale `305 passed`, `1809`, `28 EN / 28 ID` across current-state README tables, Mermaid, tree, and commands | `README.md:11-12,55,70,155-156,186,192-193`, `README.id.md:11-12,55,70,155-156,186,192-193` |
| E6 | Stale `pytest 305 passed` / `305 tests` in capstone architecture diagram and stage table | `docs/capstone/architecture.md:9,24` |
| E7 | Historical milestone packs (`docs/evidence/deployment/README.md`, `docs/evidence/docs/README.md`) lack explicit `historical: true` / `superseded_by` metadata | `docs/evidence/deployment/README.md`, `docs/evidence/docs/README.md` |
