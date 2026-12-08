---
title: Panduan Mulai Cepat
shortTitle: Mulai Cepat
summary: Jalankan DevSecOps Hub secara lokal atau di staging kontainer dengan PostgreSQL 16, migrasi terverifikasi, dan smoke test.
status: implemented
owner: Tim Rekayasa Platform
audience: Developer, engineer platform, evaluator capstone
lastVerifiedCommit: 877996c
---

## Tujuan dan Audiens {#purpose}

Panduan ini menyalakan stack DevSecOps Hub secara lengkap (PostgreSQL 16, migrasi basis data, backend FastAPI, dan frontend Next.js 16) lalu memverifikasinya dengan smoke check fail-closed yang sama seperti di lingkungan staging.

> [!NOTE]
> Gunakan `compose.staging.yml` untuk staging kontainer lokal. Jangan jalankan `compose.prod.yml` secara lokal kecuali `.env.prod` dan `Caddyfile` ber-TLS sudah disiapkan.

## Prasyarat {#prerequisites}

- Docker Engine dengan Compose v2 (`docker compose version`)
- Python 3.12+ (untuk pengembangan backend dan pengujian lokal)
- Bun 1.4+ dan Node 22+ (untuk build frontend dan skrip audit)
- Berkas `.env.staging` lokal (diabaikan Git; jangan pernah commit berkas `.env.*`)

## Langkah Memulai Staging Lokal {#startup-steps}

1. Bangun image kontainer bertag tetap dari commit saat ini:

```bash title="Bangun image backend dan frontend bertag commit"
export IMAGE_TAG=$(git rev-parse --short HEAD)
docker build -t "devsecops-hub-backend:${IMAGE_TAG}" backend
docker build -t "devsecops-hub-frontend:${IMAGE_TAG}" frontend
```

2. Jalankan PostgreSQL 16, eksekusi migrasi, lalu nyalakan backend (`:8010`) dan frontend (`:3010`):

```bash title="Jalankan stack staging lokal dan verifikasi smoke check"
docker compose -f compose.staging.yml up -d --wait
docker compose -f compose.staging.yml ps
FRONTEND_URL=http://127.0.0.1:3010 bash scripts/smoke_test.sh http://127.0.0.1:8010
```

3. Untuk pengembangan iteratif lokal tanpa membangun ulang kontainer:

```bash title="Jalankan tes backend dan server dev frontend"
cd backend && python -m pytest -q
cd ../frontend && bun install --frozen-lockfile && bun run dev
```

## Hasil yang Diharapkan {#expected-output}

Smoke check memverifikasi liveness, readiness, status, metrik, dan keterjangkauan frontend:

```text title="Output smoke test staging yang lulus"
smoke_ok base=http://127.0.0.1:8010 frontend=http://127.0.0.1:3010
```

Buka `http://127.0.0.1:3010/setup` pada basis data baru untuk membuat akun Owner awal, lalu akses `/dashboard/overview` atau `/docs`.

## Mode Kegagalan dan Pemulihan {#failure-modes}

| Kegagalan | Penyebab | Perbaikan |
| --- | --- | --- |
| Kontainer `migrate` keluar bukan nol | Checksum SQL belum cocok atau migrasi gagal | Jalankan `python scripts/migration_checksums.py --verify` dan periksa `docker compose -f compose.staging.yml logs migrate`. |
| Port `8010` atau `3010` sudah terpakai | Server lokal lain sedang memakai port tersebut | Hentikan layanan yang bentrok lalu jalankan ulang `compose up`. |
| `bun run build` gagal karena variabel env publik kosong | Berkas `.env.local` di `frontend/` belum ada | Atur `NEXT_PUBLIC_APP_URL` dan `BACKEND_INTERNAL_URL` di `frontend/.env.local` (jangan commit ke Git). |

## Catatan Keamanan, Tenant, dan Tautan Terkait {#security-and-links}

- Pendaftaran mandiri dinonaktifkan secara default (`NEXT_PUBLIC_ALLOW_SELF_SIGNUP=false`); penyiapan awal menggunakan `/setup` sekali saja, selanjutnya melalui undangan Owner atau provisi SCIM.
- Putar seluruh rahasia placeholder sebelum membuka akses di luar localhost.
- Langkah berikutnya: [Hubungkan Coding Agent](/docs/connect-coding-agent), [Policy Gate CI/CD](/docs/ci-policy-gate), dan [Runbook Rilis](/docs/runbooks-release).
- Verifikasi sumber: `compose.staging.yml` dan `docs/runbooks/release.md`.
