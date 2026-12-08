# DevSecOps Hub Deployment 10/10 Evidence Pack

**Phase:** E0 — Freeze, Measure, and Design (Baseline)
**Baseline Commit:** `f98c74031782d380fad2285345ed0dc872288f48` (`main`)
**Captured At:** 2026-12-08

## Current Score & Gate Matrix (Updated through E0–E5)

| Gate | Before (E0) | After (Target / Current) | Proof |
|---|---:|---:|---|
| Clean clone with no `.env` | fail | pending (E3/E5) | `before/compose-no-env.txt` |
| Core services healthy | fail | pending (E3/E5) | `before/design-note.md` |
| Jenkins ready, no wizard | fail | pending (E1/E5) | `before/design-note.md` |
| Job exists automatically | fail | pending (E1/E5) | `before/design-note.md` |
| Pipeline green in container | fail | pending (E2/E4/E5) | `before/design-note.md` |
| App `/status`, `/docs` EN/ID | partial | pending (E5) | `docs/evidence/docs/` |
| Cold start <=10 min | unknown | pending (E5) | `cold-start.txt` (E5) |
| Production compose untouched | pass | pass | `compose.prod.yml` unchanged |

## Baseline Checks (E0)

| Check | Result |
|---|---|
| `pytest -q` | `302 passed, 0 failed` |
| `bunx tsc --noEmit` | `0 errors` |
| `bun run lint` | `0 errors` |
| `node scripts/i18n-audit.mjs` | `1809 keys \| 0 blocking` |
| `node scripts/docs-audit.mjs` | `manifest=28 en=28 id=28 errors=0` |
| `bun run build` | `exit 0` |
| `node scripts/secret_scan.mjs` | `secret_scan_ok` |
| Clean `docker compose config` (no `.env`) | `exit 1` (`before/compose-no-env.txt`) |

See [`before/design-note.md`](./before/design-note.md) for port allocation and Docker-out-of-Docker architecture.
