---
title: Pipeline CI/CD DevSecOps Otomatis (Capstone)
shortTitle: Pipeline Capstone
summary: Tahap Jenkinsfile terverifikasi, bukti merah/hijau, SARIF dan SBOM Trivy/Semgrep, deploy/rollback staging, dan DAST OWASP ZAP.
status: implemented
owner: Tim Capstone DevSecOps
audience: Evaluator, auditor keamanan, engineer rilis, operator
lastVerifiedCommit: 510f572
---

## Tujuan dan Audiens {#purpose}

Halaman ini mendokumentasikan pipeline CI/CD DevSecOps otomatis ujung-ke-ujung pada `Jenkinsfile` yang telah diverifikasi pada lingkungan staging lokal (`compose.staging.yml`). Evaluator dan operator dapat mereproduksi setiap build, security gate, deployment staging, simulasi rollback, dan pemindaian DAST baseline langsung dari repositori ini.

## Prasyarat {#prerequisites}

- Kontroler Jenkins lokal (`http://127.0.0.1:8080`, job `devsecops-hub-ci`) dengan Python 3.12, Bun 1.4+, Node 22+, Git, dan Docker tersedia di agent.
- Berkas `.env.staging` lokal (diabaikan Git) untuk menjalankan `compose.staging.yml` pada port `8010` (backend) dan `3010` (frontend).

## Tahap Pipeline Jenkins yang Sebenarnya {#jenkins-stages}

Setiap commit pada `main` menjalankan tahap fail-closed berikut di `Jenkinsfile`:

| Tahap | Alat / Perintah | Kebijakan Kegagalan | Artefak Diarsipkan |
| --- | --- | --- | --- |
| Checkout & Probe Docker | `git rev-parse --short HEAD`, `docker info` | Gagal bila daemon Docker tidak terjangkau | Log konsol |
| Tes Backend | `pytest -q --junitxml=build-reports/pytest.xml` (`302 passed`) | Gagal jika ada satu tes gagal | `pytest.xml` |
| Pemeriksaan Frontend | `bun install --frozen-lockfile`, `typecheck`, `lint`, `build` | Gagal bila ada galat | Log konsol |
| Audit i18n & Docs | `node scripts/i18n-audit.mjs`, `node scripts/docs-audit.mjs` | Gagal bila ada masalah pemblokir i18n atau paritas/akurasi docs | Log konsol |
| Pemindaian Rahasia | `node scripts/secret_scan.mjs` | Fail-closed (keluar `1` pada pola rahasia) | Log konsol |
| SAST: Semgrep | `semgrep/semgrep:latest` (`--config auto --sarif --error backend`) | Fail-closed pada temuan pemblokir | `semgrep.sarif` |
| Build Kontainer | `docker build -t devsecops-hub-backend:<sha> backend` | Gagal bila build eror | Digest image |
| Scan Kontainer & SBOM | `aquasec/trivy:0.58.1` (`vuln,secret`, CycloneDX) | Fail-closed pada `CRITICAL`/`HIGH` yang dapat diperbaiki | `trivy.sarif`, `trivy-sbom.json` |
| Gerbang Rilis & Migrasi | `release_migration_gate.py`, `build_release_artifact.py`, `verify_release_artifact.py` | Gagal bila checksum/tanda tangan rusak | `release-manifest.json`, `app-sbom.cdx.json`, `provenance.json`, `provenance.sig` |
| SCA ke SARIF | `pip-audit`, `bun audit`, `scripts/ci/sca-to-sarif.mjs` | Konversi temuan SCA ke SARIF 2.1.0 | `sca-python.sarif`, `sca-node.sarif` |
| Smoke & Gate Push Opsional | `release_smoke_gate.py`, `scripts/ci/push-sca.mjs` | Fail-closed saat URL target disetel | Log konsol |

## Bukti Capstone Terverifikasi dan Perintah {#verified-proof}

| Klaim | Bukti Terverifikasi | Build / Pengukuran |
| --- | --- | --- |
| Gate rahasia memblokir kebocoran | Cabang sementara `demo/security-gate-red` gagal di tahap `Secret scan` (`secret_scan_failed`), lalu cabang dihapus | Jenkins `#121 FAILURE` (`2eea23f5cd8f`, `145,626 ms`) |
| SAST/SCA/Kontainer/SBOM lulus penuh | 13 artefak build diarsipkan termasuk `semgrep.sarif`, `trivy.sarif`, `trivy-sbom.json`, `provenance.sig` | Jenkins `#120 SUCCESS` (`eb5ceadfc0d0`) dan `#122 SUCCESS` (`5703873729c1`) |
| Deploy image staging nyata | `compose.staging.yml` menjalankan image backend + frontend bertag + Postgres 16 + migrasi | Sehat di `:8010` dan `:3010`, `smoke_ok` |
| Rollback kontainer nyata | Mengganti tag image `devsecops-hub-backend` dari `c99a745` ke `eb5cead` dengan `smoke_ok` pasca-rollback | **16.83 detik** waktu rollback terukur |
| Pemindaian DAST baseline | OWASP ZAP `2.17.1` passive baseline terhadap staging langsung `:3010` | **0 High**, 2 Medium, 7 Low, 5 Informational |

```bash title="Reproduksi deploy staging, smoke check, rollback, dan baseline ZAP secara lokal"
export IMAGE_TAG=$(git rev-parse --short HEAD)
docker build -t "devsecops-hub-backend:${IMAGE_TAG}" backend
docker build -t "devsecops-hub-frontend:${IMAGE_TAG}" frontend
docker compose -f compose.staging.yml up -d --wait
FRONTEND_URL=http://127.0.0.1:3010 bash scripts/smoke_test.sh http://127.0.0.1:8010

# Latihan rollback ke tag terverifikasi sebelumnya:
export IMAGE_TAG=<previous_short_sha>
docker compose -f compose.staging.yml up -d --wait
FRONTEND_URL=http://127.0.0.1:3010 bash scripts/smoke_test.sh http://127.0.0.1:8010
```

## Hasil yang Diharapkan dan Mode Kegagalan {#failure-modes}

- Commit bersih keluar dengan kode `0` pada seluruh tahap Jenkins (`result=SUCCESS`) dan mengarsipkan berkas SARIF, SBOM CycloneDX, serta provenance Ed25519.
- Bila terdapat kebocoran rahasia, temuan Semgrep pemblokir, CVE kontainer HIGH/CRITICAL yang bisa diperbaiki, atau klaim docs usang, tahap terkait segera menghentikan pipeline sebelum promosi staging.

## Catatan Keamanan, Tenant, dan Cakupan Jujur {#security-and-links}

- **Cakupan jujur**: Jenkins, build/scan Docker, `compose.staging.yml`, dan OWASP ZAP seluruhnya dijalankan pada satu host lokal. Push registri OCI eksternal dengan keyless Cosign OIDC berstatus **BLOCKED** (tidak ada kredensial registri/OIDC eksternal), dan deployment multi-host blue-green cloud maupun DAST aktif terautentikasi tidak diklaim.
- **Kebersihan rahasia**: `.env.staging` dan kredensial Jenkins tidak pernah masuk Git maupun dokumentasi publik.
- Dokumentasi terkait: [Arsitektur](/docs/architecture), [Runbook Rilis](/docs/runbooks-release), dan [Jaminan Keamanan](/docs/security-assurance).
- Verifikasi sumber: `Jenkinsfile`, `compose.staging.yml`, dan `docs/capstone/architecture.md`.
