---
title: Kinerja, Pembatasan Laju & Antrean Tugas
shortTitle: Kinerja
summary: Anggaran latensi p95 skala 100 ribu temuan, penjaga kueri O(1) di CI, DLQ tugas asinkron, dan rate limit per tenant.
status: implemented
owner: Tim Kinerja Platform
audience: Engineer backend, SRE, perencana kapasitas
lastVerifiedCommit: 510f572
---

## Tujuan dan Audiens {#purpose}

DevSecOps Hub menegakkan anggaran latensi ketat, rencana kueri SQL konstan (`O(1)`), antrean tugas asinkron dengan Dead-Letter Queue (DLQ), dan pembatasan laju berlapis agar lonjakan satu workspace tidak pernah mengganggu tenant lain maupun probe kesehatan.

## Prasyarat {#prerequisites}

- Kontainer PostgreSQL lokal (`dsh-pg`) untuk menjalankan benchmark 100 ribu temuan pada basis data sementara.
- Lingkungan tes backend (`pytest`) untuk mengeksekusi `backend/tests/test_query_budgets.py`.

## Anggaran Latensi dan Perlindungan Trafik {#budgets-and-limits}

Anggaran latensi p95 yang disepakati pada tenant berisi 100 layanan dan 100.000 temuan:

| Endpoint | Anggaran p95 | Penjaga / Indeks |
| --- | --- | --- |
| `GET /api/v1/findings?page_size=50` | `500 ms` | Indeks parsial `idx_findings_ws_active_risk_id` |
| `GET /api/v1/findings?kev_only=true&page_size=50` | `500 ms` | Indeks parsial `idx_findings_kev` |
| `GET /api/v1/services` | `500 ms` | Agregasi jumlah SQL (`O(1)` kueri) |
| `GET /api/v1/metrics/overview` | `500 ms` | Indeks MTTR SQL `idx_findings_ws_resolved_mttr` |
| `GET /api/v1/health/ready` | `100 ms` | `SELECT 1` ringan; kebal terhadap rate limit |

### Pembatasan Laju Berlapis dan Backpressure

- **Jendela geser per tenant**: `TENANT_RATE_LIMIT_REQUESTS` (bawaan `1200` permintaan / `60s` per `workspace_id`) mengembalikan HTTP `429` dengan `Retry-After`.
- **Jendela geser per token**: `TOKEN_RATE_LIMIT_REQUESTS` (bawaan `300` permintaan / `60s` per token MCP atau service account) mengembalikan HTTP `429`.
- **Backpressure in-flight**: `MAX_IN_FLIGHT_REQUESTS` (bawaan `256` permintaan serentak per worker) mengembalikan HTTP `503` dengan `Retry-After: 5`.
- **Kekebalan probe kesehatan**: `/health`, `/api/v1/health/live`, `/api/v1/health/ready`, `/api/v1/status`, dan `/metrics` selalu melewati rate limit dan backpressure.

```bash title="Jalankan penjaga kueri CI dan benchmark 100 ribu temuan sementara"
cd backend && python -m pytest tests/test_query_budgets.py tests/test_rate_limit_backpressure.py tests/test_job_queue.py -q
bash scripts/perf_100k_bench.sh
```

```bash title="Periksa DLQ tugas asinkron dan jalankan ulang tugas yang gagal"
curl -fsS -b cookies.txt "{{ORIGIN}}/api/v1/jobs?status=dead_letter"
curl -fsS -X POST -b cookies.txt "{{ORIGIN}}/api/v1/jobs/<JOB_ID>/replay"
```

## Hasil yang Diharapkan {#expected-output}

- `test_query_budgets.py` membuktikan `q_count(10x) == q_count(2x)` pada seluruh 19 endpoint daftar dan ringkasan (nol regresi N+1).
- `perf_100k_bench.sh` mengisi basis data sementara `devsecops_perf_100k`, melaporkan `p50`/`p95`/`p99` di bawah anggaran, lalu menghapus `devsecops_perf_100k` saat selesai.

## Mode Kegagalan dan Pemulihan {#failure-modes}

| Kegagalan | Penyebab | Pemulihan |
| --- | --- | --- |
| `429 Too Many Requests` pada klien sah | Polling berlebihan melampaui kuota tenant atau token | Patuhi `Retry-After` dan gunakan paginasi, bukan polling rapat. |
| Peringatan `DevSecOpsHubJobQueueDLQ` aktif | Tugas latar belakang menghabiskan percobaan `max_attempts` | Periksa `GET /api/v1/jobs?status=dead_letter`, perbaiki akar masalah, lalu panggil `POST /api/v1/jobs/{job_id}/replay`. |
| Regresi p95 > 20% saat benchmark | Filter atau urutan baru belum memiliki indeks gabungan/parsial | Jalankan `EXPLAIN (ANALYZE, BUFFERS)` dan tambahkan indeks sesuai [Kebijakan Migrasi](/docs/runbooks-migration-policy). |

## Catatan Keamanan, Tenant, dan Tautan Terkait {#security-and-links}

- Jangan pernah menjalankan `scripts/seed_100k.sql` pada basis data utama `devsecops`.
- Tabel `background_jobs` dan ember rate limit dipisahkan secara ketat per `workspace_id`.
- Panduan terkait: [Runbook Kinerja](/docs/runbooks-performance), [Pemantauan](/docs/observability), dan [Komersial & Kapasitas](/docs/commercial).
- Verifikasi sumber: `docs/runbooks/performance.md` dan `backend/tests/test_query_budgets.py`.
