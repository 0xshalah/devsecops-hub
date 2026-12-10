# DevSecOps Hub

### Cek dulu. Baru rilis.

![Halaman status DevSecOps Hub](docs/evidence/deployment/screenshots/app-overview.png)

DevSecOps sering terdengar seperti kumpulan alat yang rumit. Di repo ini, idenya satu: aplikasi jangan naik ke pengguna sebelum keamanannya diperiksa.

Repo ini berisi pipeline CI/CD yang menjalankan pemeriksaan keamanan secara otomatis, menghentikan build kalau ada temuan yang serius, lalu menyimpan bukti hasil pemeriksaan. Semua bisa dijalankan dari clone bersih dengan Docker Compose.

> Untuk pembimbing: mulai dari bagian **Jalankan dalam 5 menit**. Tidak perlu membaca PRD atau dokumen arsitektur lebih dulu.

## Apa itu DevSecOps Hub

Bayangkan sebuah gerbang sebelum rilis. Setiap perubahan kode harus lewat gerbang itu. Kalau ada secret bocor, dependency berbahaya, temuan SAST, atau image container dengan celah kritis, gerbang menutup dan build berhenti.

Kalau semua pemeriksaan lolos, build boleh lanjut. Hasil pemeriksaan tidak hilang di log terminal. Ada 13 artefak yang disimpan dan bisa diperiksa lagi:

- `pytest.xml`
- `semgrep.sarif`
- `trivy.sarif`
- `trivy-sbom.json`
- `sca-python.sarif`
- `sca-node.sarif`
- `pip-audit.json`
- `bun-audit.json`
- `app-sbom.cdx.json`
- `release-manifest.json`
- `provenance.json`
- `provenance.sig`
- `signing-public.pem`

Intinya bukan menambah alat baru. Intinya membuat keputusan rilis bisa dipertanggungjawabkan.

## Kenapa ini dibuat

Saya membangun ini setelah, saat magang, menemukan aplikasi yang tetap berjalan normal meski satu akun bisa membuka data akun lain. Tidak ada error di layar, tidak ada alarm, dan tidak ada yang tahu sampai ada yang mencoba.

Masalah seperti itu tidak selalu terlihat dari fitur. Ia ada di keputusan otorisasi: siapa boleh membuka apa. Di era AI coding, fitur dan endpoint bisa muncul lebih cepat, tetapi pemeriksaan keamanan tidak otomatis ikut cepat.

Karena itu proyek ini fokus pada satu hal: membuat pemeriksaan keamanan menjadi bagian dari alur rilis, bukan tugas tambahan di akhir.

## Jalankan dalam 5 menit

### Yang perlu disiapkan

- Docker Desktop yang sedang berjalan
- Git
- RAM minimal 8 GB
- Port `3000`, `8000`, dan `8080` tidak dipakai aplikasi lain

Tidak perlu memasang Python, Node, Bun, PostgreSQL, atau Jenkins di komputer Anda. Semua berjalan di dalam container.

### 1. Clone repo

```bash
git clone https://github.com/0xshalah/devsecops-hub.git
cd devsecops-hub
```

### 2. Nyalakan semua layanan

```bash
docker compose up -d --build
```

Build pertama bisa memakan waktu beberapa menit. Setelah selesai, cek status:

```bash
docker compose ps
```

Semua layanan harus berstatus `healthy` atau `running`.

### 3. Buat akun owner

Buka:

```text
http://localhost:3000/setup
```

Isi nama, email, password minimal 12 karakter, dan nama workspace. Halaman ini hanya muncul saat database masih kosong. Kalau sudah pernah setup, gunakan `/login`.

### 4. Buka halaman utama

| Halaman | Alamat | Yang terlihat |
|---|---|---|
| Status | `http://localhost:3000/status` | Status web, API, dan database |
| Dokumentasi | `http://localhost:3000/docs` | 28 halaman EN dan 28 halaman ID |
| Dashboard build | `http://localhost:3000/dashboard/builds` | Daftar build, stage, console, artefak |

Kalau dashboard build masih kosong, itu normal pada database baru. Lanjut ke langkah opsional di bawah.

### 5. Isi dashboard dengan data demo (opsional)

Supaya dashboard langsung ada isinya, jalankan:

```bash
docker compose exec -T db psql -U postgres -d devsecops_demo < scripts/demo/seed_demo_builds.sql
```

Di PowerShell, gunakan:

```powershell
Get-Content scripts/demo/seed_demo_builds.sql | docker compose exec -T db psql -U postgres -d devsecops_demo
```

Script ini hanya membuat tiga build contoh: `#121 FAILURE`, `#120 SUCCESS`, dan `#119 ABORTED`. Datanya bisa dihapus kapan saja dengan `docker compose down -v`.

### 6. Lihat Jenkins

Buka:

```text
http://localhost:8080
```

Login lokal:

```text
username: admin
password: devsecops-local-demo
```

Password ini hanya untuk demo di localhost. Jangan dipakai di server produksi. Di Jenkins, buka job `devsecops-hub-ci`, klik **Build Now**, lalu lihat tahap dan 13 artefak yang diarsipkan.

## Yang bisa dicoba

1. **Cek kesehatan:** buka `/status`, pastikan database, API, dan frontend aktif.
2. **Baca dokumentasi:** buka `/docs`, ganti bahasa EN dan ID.
3. **Lihat build:** buka `/dashboard/builds`, klik build `#120`, lalu lihat stage, console, dan artefak.
4. **Lihat kegagalan:** buka build `#121`, lihat bahwa secret scan menghentikan pipeline sebelum image dibuat.
5. **Jalankan pipeline asli:** dari Jenkins, klik **Build Now** pada job `devsecops-hub-ci`.
6. **Reset dari nol:** `docker compose down -v`, lalu `docker compose up -d --build`.

## Cara kerjanya

Alurnya sengaja dibuat pendek:

```text
KODE -> CEK -> RILIS / STOP -> BUKTI
```

1. **Kode masuk.** Commit atau push, termasuk kode yang ditulis dengan bantuan AI.
2. **Cek otomatis.** Pipeline memeriksa secret, dependency, kode, container, dan aplikasi.
3. **Putuskan.** Semua hijau berarti boleh rilis. Ada yang merah berarti build berhenti.
4. **Simpan bukti.** SARIF, SBOM, test report, manifest, dan signature disimpan per build.

Lima pemeriksaan yang dijalankan:

| Pemeriksaan | Pertanyaan | Alat |
|---|---|---|
| Secret | Ada password atau API key yang ikut commit? | `scripts/secret_scan.mjs` |
| Dependency | Ada library dengan celah yang diketahui? | `pip-audit`, `bun audit`, Trivy |
| Kode | Ada pola berbahaya atau authorization yang bolong? | Semgrep |
| Container | Image membawa vulnerability yang bisa dieksploitasi? | Trivy |
| Aplikasi | Ada celah dasar saat aplikasi berjalan? | OWASP ZAP baseline |

## Bukti

Status verifikasi yang dipakai di repo ini:

| Pemeriksaan | Hasil | Bukti |
|---|---|---|
| Test backend dan ASVS | `305 passed` | [jenkins-build.txt](docs/evidence/deployment/jenkins-build.txt) |
| Dokumentasi bilingual | `28` EN / `28` ID, `1809` kunci i18n | [docs evidence](docs/evidence/docs/README.md) |
| Clean-room Docker | `8/8` gate lulus | [deployment evidence](docs/evidence/deployment/README.md) |
| Artefak CI | `13` berkas, `698,839 ms` | [jenkins-build.txt](docs/evidence/deployment/jenkins-build.txt) |
| ZAP baseline | `0 High`, `2 Medium`, `7 Low`, `5 Info` | [zap/SUMMARY.md](docs/evidence/capstone/zap/SUMMARY.md) |

Waktu mulai yang tercatat: `422.51s` untuk cold start, `39.44s` untuk cached start, `16.75s` untuk warm start, dan `22.52s` untuk reset. Rollback memakan `16.83s`, roll-forward `14.95s`.

Lima klaim utama beserta buktinya:

| # | Yang dibuktikan | Bukti |
|---|---|---|
| 1 | Secret palsu membuat pipeline berhenti | [pipeline-red.txt](docs/evidence/capstone/pipeline-red.txt), [pipeline-red.png](docs/evidence/capstone/pipeline-red.png) |
| 2 | SAST, SCA, secret scan, container scan, dan SBOM berjalan | [pipeline-green.txt](docs/evidence/capstone/pipeline-green.txt), [pipeline-green.png](docs/evidence/capstone/pipeline-green.png) |
| 3 | Image nyata di-deploy ke staging | [staging-ps.txt](docs/evidence/capstone/staging-ps.txt), [staging-deploy.log](docs/evidence/capstone/staging-deploy.log), [staging-status.png](docs/evidence/capstone/staging-status.png) |
| 4 | Smoke test dan rollback image bekerja | [smoke-green.txt](docs/evidence/capstone/smoke-green.txt), [rollback.txt](docs/evidence/capstone/rollback.txt) |
| 5 | ZAP baseline dijalankan dan hasilnya dicatat | [zap-baseline.html](docs/evidence/capstone/zap/zap-baseline.html), [zap-baseline.json](docs/evidence/capstone/zap/zap-baseline.json), [zap/SUMMARY.md](docs/evidence/capstone/zap/SUMMARY.md) |

## Struktur repo

```text
devsecops-hub/
├── README.md
├── DEPLOYMENT.md
├── PRD.md
├── Jenkinsfile
├── docker-compose.yml
├── compose.staging.yml
├── compose.prod.yml
├── backend/        FastAPI, RBVM, parser SARIF, test ASVS
├── frontend/       Next.js, dashboard, dokumentasi bilingual
├── migrations/     Skema PostgreSQL dan RLS
├── ops/            Jenkins JCasC, Prometheus, Grafana
├── scripts/        Audit CI, signing, seed demo
├── docs/           Arsitektur, keamanan, runbook, bukti
├── mcp/            MCP server read-only dan scan-only
└── sdk/            SDK integrasi
```

## Dokumentasi

| Dokumen | Isi |
|---|---|
| [DEPLOYMENT.md](DEPLOYMENT.md) | Demo lokal, staging, produksi, dan rollback |
| [PRD.md](PRD.md) | Arsitektur, entitas domain, skema, API |
| [docs/capstone/architecture.md](docs/capstone/architecture.md) | Alur pipeline dan kebijakan gate |
| [docs/security/asvs-5-mapping.md](docs/security/asvs-5-mapping.md) | Pemetaan OWASP ASVS v5.0 |
| [docs/security/threat-model.md](docs/security/threat-model.md) | Threat model STRIDE |
| [docs/runbooks/release.md](docs/runbooks/release.md) | Prosedur rilis dan rollback |
| [docs/evidence/capstone/README.md](docs/evidence/capstone/README.md) | Paket bukti capstone |

## Batasan

- Semua build, scan, staging, dan ZAP berjalan di satu host lokal.
- Image dibangun dan dipindai secara lokal, belum ada push ke OCI registry eksternal.
- Signing memakai Ed25519, belum keyless Cosign OIDC.
- DAST masih pasif dan belum authenticated active DAST.
- `docker-compose.yml` adalah demo localhost, bukan konfigurasi produksi.

Batasan ini ditulis terbuka supaya pembaca tidak menganggap sistem ini lebih besar dari yang sebenarnya.

## Troubleshooting

| Masalah | Solusi |
|---|---|
| Port `8080` sudah dipakai | Hentikan layanan lain, atau jalankan Jenkins di port lain dengan `JENKINS_PORT=8088 docker compose up -d --build` |
| Container belum sehat | Tunggu 1 sampai 2 menit, lalu cek `docker compose ps` dan `docker compose logs -f backend frontend` |
| `/setup` tidak muncul | Database sudah pernah diinisialisasi. Buka `/login` |
| Dashboard build kosong | Jalankan seed demo di atas, atau hubungkan Jenkins lewat menu CI Connectors |
| Ingin mulai dari nol | `docker compose down -v`, lalu `docker compose up -d --build` |

## Verifikasi mandiri

```bash
cd backend && pytest -q
cd frontend && bunx tsc --noEmit
cd frontend && node scripts/i18n-audit.mjs
cd frontend && node scripts/docs-audit.mjs
node scripts/readme-audit.mjs
node scripts/secret_scan.mjs
```

## Kredit

Dibangun sebagai proyek capstone Semester 7 Program Studi Rekayasa Keamanan Siber, Politeknik Negeri Batam.

Frontend memakai Next.js, shadcn/ui, dan komponen open source lain yang tercatat di `frontend/package.json`. Hak atas kode tetap milik penulis repo.
