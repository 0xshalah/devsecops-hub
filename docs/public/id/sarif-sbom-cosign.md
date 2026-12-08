---
title: SARIF 2.1.0, SBOM & Attestation Artefak
shortTitle: SARIF, SBOM & Attestation
summary: Serap SARIF SAST/SCA, indeks SBOM CycloneDX/SPDX, tanda tangani provenance Ed25519 lokal, dan pahami status Cosign OIDC.
status: partial
owner: Tim Keamanan Rantai Pasok
audience: Engineer AppSec, engineer rilis, auditor kepatuhan
lastVerifiedCommit: 877996c
---

## Tujuan dan Audiens {#purpose}

DevSecOps Hub mengorelasikan temuan statis, graf dependensi perangkat lunak, dan provenance build kriptografis ke dalam satu tampilan rantai pasok workspace (`/dashboard/supply-chain`).

> [!WARNING]
> **Transparansi status (`partial`)**: Ingesti SARIF 2.1.0, pengindeksan SBOM CycloneDX/SPDX, pemindaian image Trivy, serta provenance rilis SLSA v1.0 + Ed25519 lokal sudah **diimplementasikan dan terverifikasi di Jenkins**. Push image kontainer bertanda tangan ke registri OCI eksternal dengan **keyless Cosign OIDC** berstatus **BLOCKED** di lingkungan Jenkins lokal saat ini karena kredensial registri dan identitas OIDC eksternal tidak tersedia; perintah keyless Cosign di bawah ini hanya berlaku pada jalur workflow GitHub Actions eksternal.

## Prasyarat {#prerequisites}

- Token CI terbatasi (`SCANS_TRIGGER` untuk SARIF, `SBOM_WRITE` untuk ingesti SBOM dan attestation).
- Untuk provenance Jenkins lokal: Python 3.12 dengan `cryptography`, Docker, dan `aquasec/trivy:0.58.1`.
- Untuk penandatanganan OCI GitHub Actions (jalur eksternal): izin `id-token: write` dan kredensial push registri.

## Endpoint Ingesti Terstandar {#ingest-endpoints}

| Endpoint | Format Diterima | Perilaku Utama |
| --- | --- | --- |
| `POST /api/v1/ingest/sarif` | JSON SARIF 2.1.0 | Deduplikasi berdasarkan `sha256(rule_id \| file_path \| start_line \| service_id)`, menjaga `first_seen_at`, mengevaluasi Policy Gate |
| `POST /api/v1/ingest/sbom` | JSON CycloneDX 1.4-1.7 atau SPDX 2.x | Mengekstrak komponen, PURL, lisensi, dan mengorelasikan CVE terkait |
| `POST /api/v1/ingest/attestation` | Metadata Cosign v3 / provenance SLSA | Mencatat digest image permanen `sha256:`, identitas penanda tangan, dan status verifikasi |

## Jalur Jenkins Lokal Saat Ini vs Jalur GitHub Actions {#jenkins-vs-gha}

### Jalur Jenkins Lokal Saat Ini (Terimplementasi dan Terverifikasi)

Pada `Jenkinsfile`, image kontainer dipindai dengan Trivy (`0.58.1`) untuk menghasilkan `trivy.sarif` dan CycloneDX `trivy-sbom.json`, sedangkan artefak rilis ditandatangani secara lokal memakai Ed25519 (`scripts/build_release_artifact.py` dan `scripts/verify_release_artifact.py`):

```bash title="Verifikasi SBOM Trivy dan provenance Ed25519 lokal di Jenkins"
python scripts/build_release_artifact.py --out-dir artifacts/release --ephemeral-key
python scripts/verify_release_artifact.py --dir artifacts/release
```

### Jalur Workflow GitHub Actions Eksternal (Keyless Cosign: BLOCKED di Jenkins Lokal)

Saat berjalan di GitHub Actions dengan registri OCI eksternal, sematkan image hanya berdasarkan digest permanen `sha256:<64-hex>`, bukan tag `:latest`:

```bash title="GitHub Actions Trivy CycloneDX + keyless Cosign v3 (jalur workflow eksternal)"
IMAGE_REF="ghcr.io/org/service@sha256:<64-hex-digest>"
trivy image --scanners vuln,secret --format sarif --output trivy.sarif "$IMAGE_REF"
trivy image --format cyclonedx --output sbom-cyclonedx.json "$IMAGE_REF"
cosign sign --yes --new-bundle-format "$IMAGE_REF"
cosign verify --new-bundle-format \
  --certificate-identity="https://github.com/org/repo/.github/workflows/devsecops-gate.yml@refs/heads/main" \
  --certificate-oidc-issuer="https://token.actions.githubusercontent.com" \
  "$IMAGE_REF"
```

## Hasil yang Diharapkan {#expected-output}

Pembuatan dan verifikasi provenance lokal mencetak digest serta jumlah komponen secara persis:

```text title="Output verifikasi provenance Ed25519 lokal"
release_artifact_built sha=877996c manifest_sha256=... sbom_components=78
verify_release_ok sha=877996c components=78 subjects=2
```

## Mode Kegagalan dan Pemulihan {#failure-modes}

| Kegagalan | Penyebab | Pemulihan |
| --- | --- | --- |
| `verify_release_artifact.py` keluar dengan kode `1` | Perubahan 1 byte pada `app-sbom.cdx.json` atau `provenance.json` | Bangun ulang dari checkout Git yang bersih; jangan pernah melewati verifikasi tanda tangan. |
| `422` pada `/api/v1/ingest/attestation` | Tag image tidak tetap (`:latest`) dikirim alih-alih `sha256:<64-hex>` | Ambil dan kirim digest image permanen dari `docker image inspect`. |
| Tahap Trivy gagal dengan kode `1` | Ditemukan kerentanan kontainer `CRITICAL` atau `HIGH` yang memiliki perbaikan | Perbarui base image atau paket OS/Python rentan lalu jalankan ulang Jenkins. |

## Catatan Keamanan, Tenant, dan Tautan Terkait {#security-and-links}

- Unduhan SARIF mentah (`GET /api/v1/scan-runs/{run_id}/sarif`) memverifikasi kepemilikan workspace sebelum membaca penyimpanan dan menetapkan header `X-Content-Type-Options: nosniff` serta `Content-Disposition: attachment`.
- Kunci penandatangan sementara hanya hidup di memori proses dan tidak pernah ditulis ke Git.
- Panduan terkait: [Policy Gate CI/CD](/docs/ci-policy-gate), [Rilis & Deploy](/docs/release-deploy), dan [Pipeline Capstone](/docs/capstone-pipeline).
- Verifikasi sumber: `backend/app/routes/sbom.py`, `backend/app/routes/attestations.py`, dan `scripts/build_release_artifact.py`.
