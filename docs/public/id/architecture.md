---
title: Arsitektur dan Batas Kepercayaan
shortTitle: Arsitektur
summary: Arsitektur sistem, lima entitas domain kanonis, batas kepercayaan, isolasi multi-tenant, dan alur control plane CI/CD.
status: implemented
owner: Tim Arsitektur Platform
audience: Arsitek keamanan, engineer platform, auditor, developer backend
lastVerifiedCommit: 510f572
---

## Tujuan dan Audiens {#purpose}

Dokumen ini menjelaskan cara DevSecOps Hub memisahkan runner CI tidak tepercaya, coding agent, klien browser, dan penyimpanan objek dari basis data PostgreSQL inti. Arsitek keamanan dan operator platform menggunakan panduan ini untuk meninjau batas kepercayaan sebelum deployment atau audit.

DevSecOps Hub memodelkan seluruh postur dan penegakan kebijakan pada lima entitas domain kanonis di PostgreSQL, FastAPI, TypeScript, dan MCP:

| Entitas Kanonis | Tabel Utama | Tanggung Jawab |
| --- | --- | --- |
| `Service` | `services` | Repositori atau microservice terpantau beserta tingkat paparan (`internet_facing`, `internal_prod`, `staging_dev`) |
| `ScanRun` | `scan_runs` | Catatan eksekusi CI permanen yang tertaut ke `git_sha`, pemindai, kunci arsip SARIF mentah, dan keputusan gate |
| `Finding` | `findings` | Kerentanan terdeduplikasi dengan sidik jari `sha256(rule_id \| file_path \| start_line \| service_id)` |
| `RiskScore` | `risk_scores` | Rincian RBVM ternormalisasi 0-100 yang menggabungkan CVSS, FIRST EPSS, CISA KEV, dan paparan layanan |
| `PolicyGate` | `policy_gates` | Aturan workspace yang dievaluasi fail-closed pada setiap scan run (`PASS`, `WARN`, atau `FAIL`) |

## Prasyarat {#prerequisites}

- Pemahaman dasar PostgreSQL 16, FastAPI (`backend/app`), Next.js 16 (`frontend/src`), dan Docker Compose.
- Akses baca ke root repositori jika ingin meninjau `compose.staging.yml`, `Jenkinsfile`, dan `docs/security/threat-model.md`.

## Topologi Sistem dan Alur Permintaan {#topology}

Seluruh pemanggil tidak tepercaya berhenti di lapisan API FastAPI (`backend/app/main.py`). Baik frontend maupun server MCP tidak pernah mengakses PostgreSQL secara langsung.

```text title="Batas kepercayaan control plane"
Browser (/dashboard, /docs) ---> Next.js 16 (:3000) --[/api/backend/*]--> FastAPI (:8000) ---> PostgreSQL 16
CI Runners (Jenkins/GHA/GL) ----[Bearer + HMAC-SHA256]-----------------> FastAPI (:8000) ---> Object Storage (SARIF/SBOM)
AI Coding Agents (MCP) ---------[Bearer dsh_mcp_*]---> MCP Server (:8001) ---> FastAPI (:8000)
```

Periksa batas layanan yang sedang berjalan secara lokal atau di staging:

```bash title="Periksa topologi staging dan status kesehatan"
docker compose -f compose.staging.yml ps
curl -fsS http://127.0.0.1:8010/api/v1/status
```

## Hasil yang Diharapkan {#expected-output}

Keempat layanan staging (`postgres`, `migrate` selesai dengan kode `0`, `backend`, `frontend`) melaporkan status sehat dan `/api/v1/status` mengembalikan `database: "ok"`.

```text title="Status layanan staging yang diharapkan"
backend    Up (healthy)   127.0.0.1:8010->8000/tcp
frontend   Up (healthy)   127.0.0.1:3010->3000/tcp
postgres   Up (healthy)
```

## Mode Kegagalan dan Pemulihan {#failure-modes}

| Mode Kegagalan | Dampak | Pemulihan |
| --- | --- | --- |
| Proxy Next.js tidak menjangkau `BACKEND_INTERNAL_URL` | Panggilan API dashboard mengembalikan `502` | Periksa kesehatan kontainer backend (`GET /api/v1/health/ready`) dan variabel lingkungan `BACKEND_INTERNAL_URL`. |
| Pool koneksi PostgreSQL jenuh | Lonjakan latensi serta respons `500`/`503` | Periksa `db_pool_connections` di `/metrics` dan ikuti [Runbook Kinerja](/docs/runbooks-performance). |
| Connector CI eksternal tidak terjangkau atau diblokir SSRF | Probe connector menandai `degraded` | Tinjau `/api/v1/connectors/health-slo`; IP privat/metadata memang diblokir oleh `backend/app/core/ssrf.py`. |

## Catatan Keamanan, Tenant, dan Tautan Terkait {#security-and-links}

- **Anti-BOLA**: Setiap tabel domain (kecuali cache global terdaftar seperti `threat_intel_cache`) menyertakan `workspace_id` dan diverifikasi di CI oleh `backend/tests/test_tenant_isolation.py`.
- **Enkripsi kredensial**: Rahasia connector, rahasia webhook, dan benih TOTP dienkripsi dengan AES-256-GCM terikat AAD `(workspace_id, connector_id)`.
- **Perlindungan SSRF**: Panggilan HTTP keluar memakai `safe_request` dengan pinning DNS, pemblokiran IP metadata, dan `follow_redirects=False`.
- Panduan terkait: [Jaminan Keamanan](/docs/security-assurance), [Pipeline Capstone](/docs/capstone-pipeline), dan [Rilis & Deploy](/docs/release-deploy).
- Referensi bukti: `docs/capstone/architecture.md` dan `docs/security/threat-model.md`.
