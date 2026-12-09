# Vendor Independence Baseline (Phase P0)

Baseline score at P0 (`afcb1f45`): **6/10**.

- `LocalFilesystemStorageAdapter` exists in `backend/app/services/storage_service.py:161-208`, and `docker-compose.yml` defaults to `STORAGE_PROVIDER=local` with empty `NEXT_PUBLIC_INSFORGE_*`.
- Missing for 10/10:
  1. `S3StorageAdapter` (`STORAGE_PROVIDER=s3`) with real MinIO round-trip verification.
  2. Atomic temp-rename writes, read-time SHA-256 verification, and path-traversal/crash tests on `LocalFilesystemStorageAdapter`.
  3. Non-eager `get_storage_adapter()` factory with startup validation for unknown `STORAGE_PROVIDER` values.
  4. Generic standards-compliant OIDC (`GET /api/v1/auth/oidc/{start,callback,status}`) with discovery, JWKS signature verification, PKCE `S256`, `state`/`nonce`, and stub IdP end-to-end test.
  5. Runtime frontend config endpoint (`GET /api/config` with `Cache-Control: no-store`) decoupling built images from optional provider toggles.
  6. Non-throwing `getInsforgeConfig(): Config | null` in `frontend/src/lib/insforge-server.ts` across all server callers.
  7. Optional `local-db` (Postgres 16 + migrate) and `caddy` profiles in `compose.prod.yml` so base production runs do not unconditionally bind `80:80` / `443:443`.
  8. Native-first `.env.prod.example` documenting `local`, `s3`, `oidc`, and optional `insforge`.
  9. Air-gapped execution proof with zero outbound network, zero InsForge, and zero S3.
