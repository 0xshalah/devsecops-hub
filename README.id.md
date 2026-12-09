# DevSecOps Hub

Automated DevSecOps CI/CD pipeline dan security control plane untuk rilis perangkat lunak fail-closed, pelacakan bukti SARIF/SBOM, serta verifikasi lokal yang mudah direproduksi.

Bahasa: [English](./README.md) | **Bahasa Indonesia**

## Status terverifikasi

| Pemeriksaan | Hasil | Bukti |
|---|---|---|
| Pengujian backend dan ASVS | `305 passed` | [Build Jenkins container #1](./docs/evidence/deployment/jenkins-build.txt) |
| Portal dokumentasi dwibahasa | `28` EN / `28` ID (`1809` kunci i18n, `0` blocking) | [Paket bukti dokumentasi](./docs/evidence/docs/README.md) |
| Demo Docker clean-room | `8/8` gate biner lulus | [Paket bukti deployment](./docs/evidence/deployment/README.md) |
| Artefak CI terarsip | `13` berkas per build (`698,839 ms`) | [Log Jenkins build #1](./docs/evidence/deployment/jenkins-build.txt) |
| OWASP ZAP baseline DAST | `0 High`, `2 Medium` (CSP, anti-clickjacking), `7 Low`, `5 Info` | [Ringkasan ZAP baseline](./docs/evidence/capstone/zap/SUMMARY.md) |

## Konteks capstone

| Bidang | Nilai |
|---|---|
| Program Studi | Rekayasa Keamanan Siber <!-- EDIT ME --> |
| Jenjang | <!-- EDIT ME --> |
| Semester | 7 <!-- EDIT ME --> |
| Mahasiswa | <!-- EDIT ME --> |
| NIM | <!-- EDIT ME --> |
| Instansi Magang | <!-- EDIT ME --> |
| Dosen Pembimbing | <!-- EDIT ME --> |
| Tahun | <!-- EDIT ME --> |

## Rumusan masalah, tujuan, dan ruang lingkup

### Rumusan masalah

- Keluaran pemindai keamanan (SAST, SCA, secret scan, pemindaian container, dan DAST) tersebar di log CLI dengan format yang berbeda, sehingga triase temuan menjadi lambat dan jejak audit tidak utuh.
- Pemeriksaan keamanan pada pipeline magang umumnya hanya bersifat peringatan dan belum fail-closed, sehingga secret yang bocor atau kerentanan container tingkat tinggi yang sudah ada patch tetap lolos ke staging.
- Rilis berjalan tanpa SBOM maupun manifest provenance bertanda tangan kriptografi, sehingga sulit memverifikasi paket dan artefak yang masuk ke image terpasang.
- Pengaturan CI/CD lokal sering menuntut instalasi manual Python, Node, Bun, PostgreSQL, wizard Jenkins, dan plugin, sehingga penguji kesulitan mereplikasi pipeline dari clone baru.

### Tujuan

- Menyediakan lingkungan Docker Compose satu perintah (`db`, migrasi SQL otomatis, backend FastAPI, frontend Next.js, serta Jenkins prakonfigurasi) yang langsung berjalan dari clean clone tanpa berkas `.env`.
- Menegakkan security gate fail-closed di [Jenkinsfile](./Jenkinsfile) untuk pengujian unit/ASVS, secret scan, Semgrep SAST, pemindaian image Trivy, validasi migrasi, dan release manifest bertanda tangan Ed25519.
- Menghasilkan bukti terarsip yang dapat diverifikasi (SARIF 2.1.0, CycloneDX SBOM, JUnit XML, signed provenance, laporan OWASP ZAP baseline, serta durasi rollback) bagi setiap klaim proyek.
- Menjalankan control plane multi-tenant yang menyerap temuan, menghitung prioritas risiko berbasis RBVM (`CVSS + EPSS + CISA KEV + exposure`), memicu build Jenkins dua arah, dan mencatat audit log yang tidak dapat diubah.

> **Ruang lingkup dan batasan jujur:** Seluruh build Jenkins, build Docker, pemindaian Trivy/Semgrep, deploy staging (`compose.staging.yml`), dan OWASP ZAP baseline dijalankan secara lokal pada satu host. Konfigurasi produksi tersedia pada [`compose.prod.yml`](./compose.prod.yml), sedangkan [`docker-compose.yml`](./docker-compose.yml) khusus untuk demo dan evaluasi di localhost. Push ke external OCI registry, atestasi keyless Sigstore Cosign OIDC, cloud multi-host failover, DAST aktif terautentikasi, dan penetration test pihak ketiga berbayar berada di luar ruang lingkup proyek. ZAP baseline mencatat `0 High` dan `2 Medium` temuan (header CSP dan anti-clickjacking belum terpasang pada container Next.js staging langsung tanpa Caddy); lihat [zap/SUMMARY.md](./docs/evidence/capstone/zap/SUMMARY.md).

## Arsitektur dan pipeline

Alur otomatis DevSecOps CI/CD yang diimplementasikan di [Jenkinsfile](./Jenkinsfile) dan dirinci di [docs/capstone/architecture.md](./docs/capstone/architecture.md):

```mermaid
flowchart LR
    A["Commit / Push"] --> B["Jenkins Prakonfigurasi<br/>(JCasC + auto-seeded job)"]
    B --> C["Unit, ASVS & Audit<br/>(pytest 305 passed, tsc, lint, i18n, docs, readme)"]
    C --> D["Secret, SAST & SCA<br/>(secret_scan, Semgrep --error, pip-audit, bun audit)"]
    D --> E["Container Build<br/>(devsecops-hub-backend:&lt;sha&gt;)"]
    E --> F["Trivy Scan & SBOM<br/>(trivy.sarif, trivy-sbom.json)"]
    F --> G["Signed Release Gate<br/>(cek migrasi + manifest Ed25519)"]
    G --> H["Staging Deploy & Smoke<br/>(compose.staging.yml + smoke_test.sh)"]
    H --> I["ZAP Baseline DAST<br/>(0 High, 2 Medium)"]
    I --> J["Promote / Rollback<br/>& Control Plane"]
```

### Tahapan pipeline dan security gate

| Tahap | Alat / Skrip | Kondisi gagal | Artefak terarsip / tersimpan |
|---|---|---|---|
| Checkout & cek Docker | `git rev-parse --short HEAD`, `docker info` | Daemon tidak terjangkau atau checkout gagal | Log konsol |
| Pengujian backend ASVS & unit | `pytest -q --junitxml=...` (`305 passed`) | Ada satu saja test yang gagal | `pytest.xml` |
| Typecheck, lint & build frontend | `tsc --noEmit`, `oxlint`, `bun run build` | Error tipe, lint, atau build | Log konsol |
| Audit i18n, docs & README | `i18n-audit.mjs`, `docs-audit.mjs`, `readme-audit.mjs` | Error blocking i18n, docs, tautan, atau metrik | Log konsol |
| Secret scan | `node scripts/secret_scan.mjs` | Pola secret keyakinan tinggi terdeteksi (exit 1) | Log konsol (bukti RED `#121`) |
| SAST | `semgrep/semgrep:latest` (`--config auto --error`) | Ada temuan blocking | `semgrep.sarif` |
| Container build | `docker build` (`devsecops-hub-backend:<sha>`) | Build image gagal | Digest image lokal immutable |
| Pemindaian container & SBOM | `aquasec/trivy:0.58.1` (`vuln,secret`, CycloneDX) | `CRITICAL`/`HIGH` yang punya patch (`--exit-code 1`) | `trivy.sarif`, `trivy-sbom.json` |
| Gate migrasi & penandatanganan rilis | `release_migration_gate.py`, `build_release_artifact.py`, `verify_release_artifact.py` | Migrasi tidak cocok atau tanda tangan Ed25519 tidak valid | `app-sbom.cdx.json`, `release-manifest.json`, `provenance.json`, `provenance.sig`, `signing-public.pem` |
| SCA ke SARIF | `pip-audit`, `bun audit`, `scripts/ci/sca-to-sarif.mjs` | Gagal konversi; dipakai untuk SARIF gate hub | `pip-audit.json`, `bun-audit.json`, `sca-python.sarif`, `sca-node.sarif` |
| Deploy staging & smoke test | `compose.staging.yml`, `scripts/smoke_test.sh` | Container tidak sehat atau smoke non-2xx | [`staging-deploy.log`](./docs/evidence/capstone/staging-deploy.log), [`smoke-green.txt`](./docs/evidence/capstone/smoke-green.txt) |
| Rollback & DAST baseline | Rollback `IMAGE_TAG=<prev_sha>`, `zap-baseline.py` | Smoke pasca-rollback gagal atau temuan High DAST | [`rollback.txt`](./docs/evidence/capstone/rollback.txt), [`zap-baseline.html`](./docs/evidence/capstone/zap/zap-baseline.html) |

Ke-**13 artefak terarsip** dari build Jenkins container `#1` ([`jenkins-build.txt`](./docs/evidence/deployment/jenkins-build.txt)): `pytest.xml`, `semgrep.sarif`, `trivy.sarif`, `trivy-sbom.json`, `sca-python.sarif`, `sca-node.sarif`, `pip-audit.json`, `bun-audit.json`, `app-sbom.cdx.json`, `release-manifest.json`, `provenance.json`, `provenance.sig`, dan `signing-public.pem`.

## Lima klaim capstone dan bukti visual

| # | Klaim | Build / SHA | Bukti |
|---|---|---|---|
| 1 | Secret palsu membuat pipeline menjadi **RED** | `#121 FAILURE` (`2eea23f5cd8f`) | [`pipeline-red.txt`](./docs/evidence/capstone/pipeline-red.txt), [`pipeline-red.png`](./docs/evidence/capstone/pipeline-red.png) |
| 2 | SAST, SCA, secret scan, container scan, dan SBOM berjalan otomatis | `#120 SUCCESS` (`eb5ceadfc0d0`), container `#1` (`698,839 ms`, `13` artefak) | [`pipeline-green.txt`](./docs/evidence/capstone/pipeline-green.txt), [`pipeline-green.png`](./docs/evidence/capstone/pipeline-green.png), [`jenkins-build.txt`](./docs/evidence/deployment/jenkins-build.txt) |
| 3 | Image hasil build nyata ter-deploy ke staging | `c99a745` (`compose.staging.yml`) | [`staging-ps.txt`](./docs/evidence/capstone/staging-ps.txt), [`staging-deploy.log`](./docs/evidence/capstone/staging-deploy.log), [`staging-status.png`](./docs/evidence/capstone/staging-status.png) |
| 4 | Smoke test dan rollback image nyata berjalan terukur | `c99a745` <-> `eb5cead` (`16.83s` rollback, `14.95s` roll-forward) | [`smoke-green.txt`](./docs/evidence/capstone/smoke-green.txt), [`rollback.txt`](./docs/evidence/capstone/rollback.txt) |
| 5 | Laporan OWASP ZAP baseline DAST tersedia | `c99a745` (`0 High`, `2 Medium`, `7 Low`, `5 Info`) | [`zap-baseline.html`](./docs/evidence/capstone/zap/zap-baseline.html), [`zap-baseline.json`](./docs/evidence/capstone/zap/zap-baseline.json), [`zap/SUMMARY.md`](./docs/evidence/capstone/zap/SUMMARY.md) |

<table>
  <tr>
    <td align="center" width="33%">
      <a href="./docs/evidence/capstone/pipeline-red.png"><img src="./docs/evidence/capstone/pipeline-red.png" alt="Kegagalan fail-closed secret scan gate Jenkins RED" width="100%" /></a><br />
      <sub>1. Secret gate fail-closed (RED #121)</sub>
    </td>
    <td align="center" width="33%">
      <a href="./docs/evidence/deployment/screenshots/jenkins-build.png"><img src="./docs/evidence/deployment/screenshots/jenkins-build.png" alt="Jenkins container build 1 hijau dengan 13 artefak" width="100%" /></a><br />
      <sub>2. Jenkins container #1 GREEN (13 artefak)</sub>
    </td>
    <td align="center" width="33%">
      <a href="./docs/evidence/deployment/screenshots/app-overview.png"><img src="./docs/evidence/deployment/screenshots/app-overview.png" alt="Halaman status control plane beroperasi normal" width="100%" /></a><br />
      <sub>3. Control plane /status beroperasi normal</sub>
    </td>
  </tr>
</table>

## Mulai cepat (demo Docker tanpa setup)

Jalankan seluruh layanan (`db`, `migrate` idempoten, `backend` FastAPI, `frontend` Next.js, dan `jenkins` prakonfigurasi dengan job `devsecops-hub-ci`) dari clean clone tanpa berkas `.env` dan tanpa memasang Python, Node, Bun, atau Jenkins di host:

```bash
git clone https://github.com/0xshalah/devsecops-hub.git
cd devsecops-hub
docker compose up -d --build
```

| Layanan / Aksi | Alamat atau perintah | Catatan |
|---|---|---|
| Frontend | `http://localhost:3000` | `/setup`, `/status`, `/docs` dwibahasa (`28` EN / `28` ID) |
| Backend API | `http://localhost:8000/api/v1/status` | Tersedia juga `/health` dan `/metrics`; Postgres tetap internal (tanpa port host `5432`) |
| Jenkins | `http://localhost:8080` | Tanpa wizard; `admin` / `devsecops-local-demo` (**kata sandi demo khusus localhost**, jangan dipakai di produksi; ubah lewat `JENKINS_ADMIN_PASSWORD`) |
| Profil opsional | `--profile observability`, `--profile mcp`, `--profile dast` | Prometheus `:9090` + Grafana `:3001`, MCP `:8001`, atau ZAP baseline sekali jalan |
| Reset volume | `docker compose down -v && docker compose up -d --build` | Menghapus volume database dan Jenkins lalu menjalankan ulang migrasi dari awal |

Catatan waktu uji clean-room di [`docs/evidence/deployment/cold-start.txt`](./docs/evidence/deployment/cold-start.txt): `422.51s` cold start tanpa cache, `39.44s` clean clone dengan cache, `16.75s` warm restart, dan `22.52s` reset dari database kosong. Karena host pengujian sudah menjalankan layanan Jenkins Windows pada port `8080`, pengambilan bukti memakai `JENKINS_PORT=8088`; mesin penguji yang bersih langsung memakai `8080` tanpa pengaturan tambahan.

## Panduan demo 5 langkah untuk penguji

1. **Periksa status layanan:** Buka `http://localhost:3000/status` dan `http://localhost:8000/api/v1/status` untuk memastikan antarmuka web, API, dan database PostgreSQL 16 yang sudah bermigrasi berstatus operasional.
2. **Uji dokumentasi dwibahasa:** Buka `http://localhost:3000/docs` lalu ganti bahasa antara English (`28` halaman) dan Bahasa Indonesia (`28` halaman).
3. **Jalankan pipeline di Jenkins container:** Buka `http://localhost:8080`, masuk dengan akun demo localhost, buka pipeline `devsecops-hub-ci` yang sudah otomatis terdaftar, klik **Build Now**, lalu tinjau `13` artefak yang terarsip.
4. **Jalankan uji keamanan atau profil tambahan:** Eksekusi `pytest -m security -v` untuk rangkaian OWASP ASVS v5.0, atau jalankan `docker compose --profile observability up -d` (Grafana `:3001` dengan dashboard otomatis `ops/grafana/dashboard.json`).
5. **Verifikasi reset idempoten:** Jalankan `docker compose down -v` lalu `docker compose up -d --build` dan pastikan `/api/v1/status` serta `/job/devsecops-hub-ci/api/json` kembali menjawab HTTP `200`.

## Pemetaan standar keamanan siber

| Domain / Standar | Kontrol yang diimplementasikan | Verifikasi / Referensi |
|---|---|---|
| OWASP ASVS v5.0 | Validasi JWT, CORS ketat, RBAC/SoD, anti-IDOR `404`, SSRF guard, batas path traversal, AES-256-GCM, webhook anti-replay | [`docs/security/asvs-5-mapping.md`](./docs/security/asvs-5-mapping.md), [`backend/tests/test_security_asvs.py`](./backend/tests/test_security_asvs.py) |
| STRIDE threat model | Batas kepercayaan sistem, permukaan serangan, mitigasi, dan risiko residu yang dipetakan ke kode | [`docs/security/threat-model.md`](./docs/security/threat-model.md) |
| Supply chain | CycloneDX 1.6 SBOM, release manifest bertanda tangan Ed25519, pemindaian fail-closed Trivy; push OCI eksternal dan keyless Sigstore OIDC di luar ruang lingkup | [`docs/evidence/capstone/README.md`](./docs/evidence/capstone/README.md), [`scripts/build_release_artifact.py`](./scripts/build_release_artifact.py) |
| RBVM & policy gate | Penilaian risiko dari `CVSS + EPSS + CISA KEV + service exposure`, deduplikasi SARIF 2.1.0, dan evaluasi policy gate fail-closed | [`PRD.md`](./PRD.md), [`docs/public/id/rbvm-policy-gates.md`](./docs/public/id/rbvm-policy-gates.md) |
| Defense in depth | PostgreSQL RLS pada tabel tenant, enkripsi kredensial AES-256-GCM AAD, blokir SSRF, anti-IDOR `404`, dan immutable audit log | [`backend/tests/test_security_asvs.py`](./backend/tests/test_security_asvs.py), [`docs/compliance/evidence-pack.md`](./docs/compliance/evidence-pack.md) |
| Hardening produksi | Container non-root read-only, TLS melalui Caddy, `COOKIE_SECURE=true`, tanpa Jenkins, dan tanpa Docker socket pada compose produksi | [`compose.prod.yml`](./compose.prod.yml), [`backend/tests/test_deploy_guardrails.py`](./backend/tests/test_deploy_guardrails.py) |
| Tata kelola MCP & AI | Thin-wrapper MCP server di atas REST (`DEPLOY=false`), scoped token, gerbang persetujuan manusia, dan kill switch | [`mcp/`](./mcp/), [`docs/public/id/ai-mcp-governance.md`](./docs/public/id/ai-mcp-governance.md) |

## Peta repositori dan indeks dokumentasi

```text
devsecops-hub/
├── backend/         Control plane FastAPI, mesin RBVM, parser SARIF, 305 pytest test
├── frontend/        Dashboard Next.js 16, portal /docs dwibahasa (28 EN / 28 ID)
├── mcp/             Thin-wrapper MCP server (Streamable HTTP + stdio, scan-only)
├── ops/             Image Jenkins prakonfigurasi (JCasC + seed job), Prometheus, Grafana
├── migrations/      Skrip migrasi skema PostgreSQL dan RLS berurutan
├── scripts/ci/      Konverter SCA-ke-SARIF dan helper push gate CI ke hub
└── docs/
    ├── capstone/    Diagram alur arsitektur CI/CD dan rincian tahap pipeline
    ├── evidence/    Paket bukti capstone, deployment clean-room, docs, dan README
    ├── security/    STRIDE threat model dan pemetaan OWASP ASVS v5.0
    ├── runbooks/    Prosedur rilis, rollback, backup/restore, DR game day, observability
    └── public/      Sumber dokumentasi dwibahasa (en/ dan id/)
```

| Dokumen | Fungsi |
|---|---|
| [`PRD.md`](./PRD.md) | Arsitektur lengkap, entitas domain kanonis, skema PostgreSQL, dan spesifikasi API/MCP |
| [`DEPLOYMENT.md`](./DEPLOYMENT.md) | Panduan deployment demo lokal, staging (`compose.staging.yml`), dan produksi (`compose.prod.yml`) |
| [`Jenkinsfile`](./Jenkinsfile) | Pipeline deklaratif DevSecOps CI/CD multi-tahap (mendukung container Linux dan Windows) |
| [`docs/capstone/architecture.md`](./docs/capstone/architecture.md) | Diagram alur pipeline capstone dan kebijakan kegagalan setiap tahap |
| [`docs/evidence/capstone/README.md`](./docs/evidence/capstone/README.md) | Lima klaim capstone beserta build RED/GREEN, deploy staging, uji rollback, dan ZAP baseline |
| [`docs/evidence/deployment/README.md`](./docs/evidence/deployment/README.md) | Bukti `8/8` gate clean-room clone, durasi cold/warm, dan 5 tangkapan layar Chrome CDP |
| [`docs/security/threat-model.md`](./docs/security/threat-model.md) | Dokumen formal STRIDE threat model dan analisis batas kepercayaan |
| [`docs/security/asvs-5-mapping.md`](./docs/security/asvs-5-mapping.md) | Matriks keterlacakan persyaratan OWASP ASVS v5.0 ke pengujian otomatis |
| [`docs/compliance/evidence-pack.md`](./docs/compliance/evidence-pack.md) | Struktur paket bukti audit dan artefak kepatuhan |
| [`docs/runbooks/release.md`](./docs/runbooks/release.md) | Prosedur verifikasi rilis staging dan rollback container image |
| [`docs/public/en/introduction.md`](./docs/public/en/introduction.md) / [`docs/public/id/introduction.md`](./docs/public/id/introduction.md) | Halaman sumber untuk portal interaktif `/docs` (`28` EN / `28` ID) |

## Perintah verifikasi dan hasil yang diharapkan

```bash
# Pengujian unit backend + regresi keamanan OWASP ASVS v5.0 (harapan: 305 passed, 0 failed)
cd backend && pytest -q
cd backend && pytest -m security -v

# Typecheck frontend, lint, audit i18n, audit docs, dan build (harapan: semua exit 0)
cd frontend && bunx tsc --noEmit && bun run lint
cd frontend && node scripts/i18n-audit.mjs   # 1809 keys, 0 blocking
cd frontend && node scripts/docs-audit.mjs   # 28 EN / 28 ID, 0 errors
cd frontend && bun run build

# Gate audit README dan kebersihan secret repositori (harapan: readme_audit_ok, secret_scan_ok)
node scripts/readme-audit.mjs
node scripts/secret_scan.mjs
```

## Batasan dan hal di luar tujuan proyek

- **Eksekusi pada satu host:** Jenkins (`localhost:8080`), build/pemindaian Docker, staging (`compose.staging.yml`), dan OWASP ZAP berjalan pada satu host lokal. Failover cloud multi-host bukan bagian dari capstone ini.
- **Tanpa push OCI eksternal atau keyless Cosign OIDC:** Image dibangun, diambil digest-nya, dan dipindai secara lokal; release manifest ditandatangani dengan kunci Ed25519 (`--ephemeral-key` di CI), bukan log transparansi OIDC publik.
- **Hanya DAST pasif baseline:** OWASP ZAP berjalan pasif terhadap rute staging tanpa autentikasi dan mencatat `0 High`, `2 Medium` (header CSP dan anti-clickjacking belum terpasang pada Next.js langsung tanpa Caddy), `7 Low`, serta `5 Informational` ([`zap/SUMMARY.md`](./docs/evidence/capstone/zap/SUMMARY.md)). DAST aktif terautentikasi dan penetration test pihak ketiga berbayar tidak dilakukan.
- **Batas demo dan produksi:** Konfigurasi produksi tersedia pada [`compose.prod.yml`](./compose.prod.yml) (dijaga oleh [`test_deploy_guardrails.py`](./backend/tests/test_deploy_guardrails.py)), sedangkan [`docker-compose.yml`](./docker-compose.yml) memasang `/var/run/docker.sock` hanya pada container Jenkins demo serta memakai kata sandi demo khusus localhost untuk evaluasi.

## Kredit dan catatan repositori

- Dibangun sebagai proyek akhir magang (capstone) Semester 7 Program Studi Rekayasa Keamanan Siber.
- Kerangka antarmuka dashboard frontend dibangun di atas atribusi starter Next.js + shadcn/ui yang tercatat pada [`frontend/package.json`](./frontend/package.json).
- Saat ini belum ada berkas `LICENSE` terpisah di repositori; seluruh hak tetap berada pada penulis repositori kecuali ditentukan lain.
