---
title: Rekayasa Rilis, Staging & Feature Flags
shortTitle: Rilis & Deploy
summary: Bundel rilis Ed25519 tetap, gerbang migrasi, deploy dan rollback staging compose lokal, serta feature flag canary sisi server.
status: implemented
owner: Tim Rekayasa Rilis
audience: Engineer rilis, operator DevOps, pimpinan platform
lastVerifiedCommit: 510f572
---

## Tujuan dan Audiens {#purpose}

DevSecOps Hub memisahkan verifikasi CI otomatis (`Jenkinsfile`) dari deployment eksplisit. Operator membuat artefak rilis bertanda tangan, memverifikasi keamanan migrasi, men-deploy tag image kontainer tetap ke staging (`compose.staging.yml`), mencatat deployment dan rollback di `/api/v1/platform/deployments`, serta meluncurkan perubahan berisiko secara bertahap lewat feature flag canary sisi server.

## Prasyarat {#prerequisites}

- Build Jenkins hijau pada SHA commit tujuan yang persis.
- Berkas `.env.staging` lokal (diabaikan Git) untuk `compose.staging.yml`, atau `.env.prod` dari secret manager untuk produksi.
- Izin `settings:write_policy` atau `Owner` untuk mencatat deployment dan mengelola feature flag.

## Artefak Rilis, Deployment, dan Feature Flags {#release-workflows}

| Kapabilitas | Skrip / Endpoint | Kegunaan |
| --- | --- | --- |
| Bangun artefak bertanda tangan | `scripts/build_release_artifact.py` | Membuat `release-manifest.json`, CycloneDX 1.5 `app-sbom.cdx.json`, SLSA v1.0 `provenance.json`, dan Ed25519 `provenance.sig` |
| Verifikasi artefak | `scripts/verify_release_artifact.py` | Memverifikasi tanda tangan Ed25519 dan digest SHA-256 subjek (gagal pada perubahan 1 byte) |
| Gerbang migrasi | `scripts/release_migration_gate.py` | Menggagalkan rilis jika checksum, berkas rollback, atau penjaga idempotensi tidak lulus |
| Buku besar deployment | `GET/POST /api/v1/platform/deployments`, `POST /api/v1/platform/deployments/rollback` | Mencatat `actor`, `git_sha`, `environment`, `smoke_passed`, dan `duration_seconds` |
| Feature flag & canary | `GET/PUT /api/v1/platform/feature-flags/{flag_key}`, `.../evaluate`, `.../canary-probe` | Peluncuran persentase deterministik (`0-100%`) yang ditegakkan di sisi server per workspace |

```bash title="Verifikasi gerbang migrasi, bangun bundel bertanda tangan, dan deploy tag staging"
python scripts/release_migration_gate.py
python scripts/build_release_artifact.py --out-dir artifacts/release --ephemeral-key
python scripts/verify_release_artifact.py --dir artifacts/release

export IMAGE_TAG=$(git rev-parse --short HEAD)
docker compose -f compose.staging.yml up -d --wait
FRONTEND_URL=http://127.0.0.1:3010 bash scripts/smoke_test.sh http://127.0.0.1:8010
```

```bash title="Atur peluncuran feature flag canary 10%"
curl -fsS -X PUT -b cookies.txt -H "Content-Type: application/json" \
  "{{ORIGIN}}/api/v1/platform/feature-flags/new-triage-engine" \
  -d '{"enabled":true,"rollout_percentage":10,"description":"Canary rollout for triage v2"}'
```

## Hasil yang Diharapkan {#expected-output}

- `verify_release_artifact.py` menampilkan `verify_release_ok` dengan `git_sha` dan jumlah komponen SBOM yang tepat.
- `smoke_test.sh` menampilkan `smoke_ok base=http://127.0.0.1:8010 frontend=http://127.0.0.1:3010`.
- Rollback ke `IMAGE_TAG` sebelumnya selesai dan lulus smoke check di bawah 20 detik pada staging lokal (`16.83s` terukur saat verifikasi Capstone).

## Mode Kegagalan dan Pemulihan {#failure-modes}

| Kegagalan | Penyebab | Pemulihan |
| --- | --- | --- |
| `smoke_test.sh` keluar bukan nol setelah deploy | Image baru gagal pada `/api/v1/health/ready` atau `/status` | Segera setel `IMAGE_TAG=<previous_sha>` lalu jalankan `docker compose -f compose.staging.yml up -d --wait`. |
| `release_migration_gate.py` gagal | Migrasi yang sudah diterapkan diubah atau berkas `.down.sql` belum ada | Tambahkan migrasi maju baru + rollback lalu jalankan `python scripts/migration_checksums.py --update`. |
| Kelompok canary mengalami kenaikan 5xx | Bug fitur di balik canary flag | Setel `rollout_percentage: 0` atau `enabled: false` lewat `PUT /api/v1/platform/feature-flags/{flag_key}`. |

## Catatan Keamanan, Tenant, dan Tautan Terkait {#security-and-links}

- Push ke registri OCI eksternal dengan keyless Cosign OIDC berstatus **BLOCKED** di lingkungan host tunggal lokal ini; penandatanganan Ed25519 lokal dan verifikasi digest image ditegakkan sebagai gantinya.
- Evaluasi feature flag dan catatan deployment dipisahkan per workspace.
- Panduan terkait: [Runbook Rilis](/docs/runbooks-release), [Runbook Kebijakan Migrasi](/docs/runbooks-migration-policy), dan [Pipeline Capstone](/docs/capstone-pipeline).
- Verifikasi sumber: `docs/runbooks/release.md`, `backend/app/routes/release_ops.py`, dan `backend/app/routes/feature_flags.py`.
