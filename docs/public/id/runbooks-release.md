---
title: "Runbook: Rilis & Rollback"
shortTitle: Runbook Rilis
summary: Daftar periksa rilis operator, deployment staging compose lokal, rollback satu perintah, dan larangan keselamatan rilis.
status: implemented
owner: Tim Rekayasa Rilis
audience: Operator rilis, engineer DevOps
lastVerifiedCommit: 510f572
---

## Tujuan dan Audiens {#purpose}

Jenkins hanya membangun dan menguji; ia tidak pernah men-deploy secara diam-diam. Runbook ini memandu operator membuat artefak rilis bertanda tangan, men-deploy tag kontainer tetap ke staging lokal (`compose.staging.yml`), menjalankan smoke check fail-closed, dan melakukan rollback cepat jika terjadi regresi.

## Prasyarat {#prerequisites}

- Build CI Jenkins hijau pada SHA commit target yang persis (`result=SUCCESS`).
- Cadangan PostgreSQL terverifikasi terbaru (`scripts/backup_postgres.sh`).
- Dry-run migrasi lulus (`scripts/migration_dry_run.sh`) dan `scripts/release_migration_gate.py`.
- Berkas `.env.staging` (diabaikan Git) untuk staging lokal atau `.env.prod` dari secret manager untuk produksi.

## Daftar Periksa Rilis dan Perintah {#checklist}

- Pastikan `.env.staging` atau `.env.prod` tersedia dan tidak terlacak di Git.
- Bangun dan verifikasi bundel rilis bertanda tangan Ed25519 (`scripts/build_release_artifact.sh`).
- Bangun image kontainer backend dan frontend bertag (`IMAGE_TAG=<short_sha>`).
- Deploy stack staging (`compose.staging.yml`) dan tunggu kontainer berstatus sehat.
- Jalankan `scripts/smoke_test.sh` dan pastikan keluar `smoke_ok` sebelum promosi.

```bash title="Bangun artefak bertanda tangan, deploy tag staging, dan verifikasi smoke check"
bash scripts/build_release_artifact.sh artifacts/release

export IMAGE_TAG=$(git rev-parse --short HEAD)
docker build -t "devsecops-hub-backend:${IMAGE_TAG}" backend
docker build -t "devsecops-hub-frontend:${IMAGE_TAG}" frontend
docker compose -f compose.staging.yml up -d --wait
FRONTEND_URL=http://127.0.0.1:3010 bash scripts/smoke_test.sh http://127.0.0.1:8010
curl -fsS http://127.0.0.1:3010/status >/dev/null
```

## Prosedur Rollback {#rollback}

Alihkan `IMAGE_TAG` kembali ke SHA commit sehat sebelumnya (pergantian image kontainer nyata, terukur **16.83 detik** di staging lokal) lalu ulangi smoke check:

```bash title="Rollback image kontainer staging dan verifikasi kesehatan"
export IMAGE_TAG=<previous_short_sha>
docker compose -f compose.staging.yml up -d --wait
FRONTEND_URL=http://127.0.0.1:3010 bash scripts/smoke_test.sh http://127.0.0.1:8010

# Atau catat rollback lewat skrip pembantu rilis:
bash scripts/rollback_release.sh --env staging --target-url http://127.0.0.1:8010
```

Jika rilis memuat perubahan skema yang tidak kompatibel ke belakang, pulihkan cadangan basis data pra-deploy terlebih dahulu sebelum melakukan rollback image aplikasi.

## Jangan Lakukan Ini {#do-not-do-this}

> [!CAUTION]
> - **Jangan** menjalankan `compose.prod.yml` untuk staging lokal tanpa `.env.prod` dan `Caddyfile`.
> - **Jangan** men-deploy tag `:latest` yang dapat berubah; selalu kunci `IMAGE_TAG` pada short Git SHA terverifikasi.
> - **Jangan** mempromosikan rilis ketika `smoke_test.sh` atau `verify_release_artifact.py` keluar bukan nol.
> - **Jangan** menghapus atau mengganti nama kolom basis data aktif pada rilis yang sama saat bacaan baru dihentikan.

## Hasil yang Diharapkan dan Tautan Terkait {#expected-output}

- Deploy dan rollback yang berhasil sama-sama mencetak `smoke_ok base=http://127.0.0.1:8010 frontend=http://127.0.0.1:3010` serta mencatat jejak audit di `/api/v1/platform/deployments`.
- Push registri OCI eksternal dengan keyless Cosign OIDC berstatus **BLOCKED** di lingkungan host tunggal lokal ini (tidak ada kredensial registri/OIDC eksternal).
- Dokumentasi terkait: [Rilis & Deploy](/docs/release-deploy), [Runbook Kebijakan Migrasi](/docs/runbooks-migration-policy), dan [Pipeline Capstone](/docs/capstone-pipeline).
- Verifikasi sumber: `docs/runbooks/release.md`, `scripts/deploy_release.py`, dan `scripts/rollback_release.py`.
