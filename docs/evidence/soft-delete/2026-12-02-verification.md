# Soft delete verification, 2026-12-02

## Commands

```bash
cd backend
C:/Users/Administrator/Projects/devsecops-hub-dev/venv/Scripts/python.exe -m pytest -q
# 218 passed, 311 warnings in 91.03s

cd frontend
bunx tsc --noEmit              # exit 0
bun run lint                   # exit 0, warnings only
node scripts/i18n-audit.mjs    # keys: 1575 | blocking issues: 0
bun run build                  # Compiled successfully
```

## Migrations applied locally

```bash
docker exec -i dsh-pg psql -U postgres -d devsecops < migrations/20261202120000_soft-delete.sql
docker exec -i dsh-pg psql -U postgres -d devsecops < migrations/20261202130000_account-deletion.sql
```

`services` has `deleted_at`, `deleted_by`, `delete_reason`, plus
`uq_service_workspace_name_active`; `account_deletion_requests` exists with a unique
`user_id`.

## API smoke on a fresh server

```text
GET  /api/v1/account/deletion  -> 200 {"status":"none",...}
GET  /api/v1/trash             -> 200 counts for 10 types, grace_days 30
POST /api/v1/account/deletion  -> 200 pending, execute_after +7 days
DELETE /api/v1/account/deletion-> 200 {"status":"cancelled"}
```

## Covered by `backend/tests/test_soft_delete.py` (14 tests)

- service archive hides it, name can be reused, second archive is idempotent
- findings bulk archive and restore
- connector archive removes it from CI target selection
- saved view archive
- purge blocks before grace, purge-expired removes after grace
- cross-tenant archive returns 404
- developer without `records:delete` gets 403
- scan run archive keeps list clean
- policy archive and restore
- workspace archive requires the name, hides it, restores, last owner cannot leave
- account deletion request has seven day grace and can be cancelled

## Jenkins

Job `devsecops-hub-ci` build **#67 SUCCESS** on code commit
`2d17afc56219b8a63400d6e1129907e1bffed920`, duration 201 s.
Build URL: `http://127.0.0.1:8080/job/devsecops-hub-ci/67/`.

## Known limits

- Purge-expired has no scheduler in this repo; call `POST /api/v1/trash/purge-expired`
  from cron.
- Account deletion records the request and grace window; the final auth-store deletion is
  an operator step, because users live in InsForge rather than the Postgres schema.
