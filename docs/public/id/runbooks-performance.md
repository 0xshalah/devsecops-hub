---
title: "Runbook: Triase Kinerja & Benchmark 100k"
shortTitle: Runbook Kinerja
summary: Diagnosis lonjakan latensi p95, regresi kueri N+1, lonjakan rate limit, dan antrean DLQ tugas latar belakang secara aman.
status: implemented
owner: Tim Kinerja Platform
audience: SRE, engineer backend
lastVerifiedCommit: 510f572
---

## Tujuan dan Audiens {#purpose}

Gunakan runbook ini saat `/api/v1/platform/observability/summary` atau Prometheus menunjukkan latensi p95 melampaui anggaran 500 ms, saat `rate_limit_rejections_total` melonjak, atau saat peringatan `DevSecOpsHubJobQueueDLQ` aktif.

## Prasyarat {#prerequisites}

- Akses ke `/metrics`, `/api/v1/platform/observability/summary`, dan `/api/v1/jobs?status=dead_letter`.
- Kontainer `dsh-pg` lokal bila hendak menjalankan benchmark sementara skala 100 ribu temuan.

## Daftar Periksa Triase dan Perintah {#checklist}

- Temukan template rute terlambat melalui `GET /api/v1/platform/observability/summary` dan `http_request_duration_seconds_bucket`.
- Periksa `db_pool_connections{state="checkedout"}` untuk mendeteksi kejenuhan pool koneksi.
- Periksa `rate_limit_rejections_total{scope=...}` (`tenant`, `token`, atau `backpressure`).
- Tinjau `job_queue_dlq_depth` serta `GET /api/v1/jobs?status=dead_letter`.
- Reproduksi rencana kueri pada basis data sementara memakai `EXPLAIN (ANALYZE, BUFFERS)`.

```bash title="Jalankan tes anggaran kueri N+1 dan benchmark PostgreSQL 100k sementara"
cd backend && python -m pytest tests/test_query_budgets.py tests/test_rate_limit_backpressure.py -q
cd .. && bash scripts/perf_100k_bench.sh
```

## Mitigasi dan Rollback {#rollback}

- Jika filter atau pengurutan baru memicu regresi p95 > 20%, rollback image rilis ([Runbook Rilis](/docs/runbooks-release)) atau nonaktifkan feature flag (`PUT /api/v1/platform/feature-flags/{flag_key}` dengan `enabled: false`).
- Jika satu workspace atau token membanjiri API, pastikan pembatas per tenant (`1200/60s`) dan per token (`300/60s`) mengisolasi dampak sambil `/api/v1/health/ready` tetap `200 OK`.
- Setelah gangguan layanan hilir pemicu DLQ pulih, putar ulang tugas melalui `POST /api/v1/jobs/{job_id}/replay`.

## Jangan Lakukan Ini {#do-not-do-this}

> [!CAUTION]
> - **Jangan** menjalankan `scripts/seed_100k.sql` pada basis data aktif `devsecops`.
> - **Jangan** me-restart backend untuk menyembunyikan kueri tak terbatas; tangkap dulu kueri lambat dan `trace_id`.
> - **Jangan** mematikan kekebalan endpoint kesehatan saat menyetel rate limit atau `MAX_IN_FLIGHT_REQUESTS`.

## Hasil yang Diharapkan dan Tautan Terkait {#expected-output}

- `test_query_budgets.py` lulus dengan jumlah kueri konstan `O(1)` (`q_count(10x) == q_count(2x)`).
- `perf_100k_bench.sh` melaporkan seluruh endpoint di bawah p95 `500 ms` (`100 ms` untuk `/api/v1/health/ready`) lalu menghapus `devsecops_perf_100k` secara bersih.
- Dokumentasi terkait: [Kinerja & Kuota](/docs/performance), [Runbook Pemantauan](/docs/runbooks-observability), dan [Runbook Kebijakan Migrasi](/docs/runbooks-migration-policy).
- Verifikasi sumber: `docs/runbooks/performance.md` dan `scripts/perf_100k_bench.sh`.
