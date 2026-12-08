---
title: "Runbook: Pemantauan & Respons Insiden"
shortTitle: Runbook Pemantauan
summary: Daftar periksa triase peringatan on-call, rollback mode pemeliharaan, perintah pelacakan trace, dan larangan insiden.
status: implemented
owner: Tim Site Reliability Engineering
audience: SRE on-call, operator platform
lastVerifiedCommit: 510f572
---

## Tujuan dan Audiens {#purpose}

Prosedur langkah demi langkah untuk menangani gangguan backend, galat basis data, lonjakan 5xx, kegagalan cron, galat autentikasi connector, serta peringatan burn rate error budget SLO. Diturunkan langsung dari runbook operasional `docs/runbooks/observability.md`.

## Prasyarat {#prerequisites}

- Akses terminal ke log backend (`app.access` JSON stdout) dan `/metrics` (dengan `METRICS_TOKEN` bila dikonfigurasi).
- Sesi terautentikasi berizin `audit:read` untuk `/api/v1/platform/observability/traces/{trace_id}`.

## Daftar Periksa Operator dan Perintah Triase {#checklist-and-commands}

- Tetapkan tingkat keparahan dan penanggung jawab insiden, lalu tuliskan dampak pelanggan dalam satu kalimat.
- Catat waktu mulai, waktu deteksi, `workspace_id` terdampak, `request_id`, dan `trace_id`.
- Periksa liveness, readiness, status, serta seri Prometheus `db_up` dan `http_requests_total`.
- Terapkan mitigasi (mode pemeliharaan atau rollback rilis) lalu verifikasi pemulihan di `/metrics`.
- Pastikan ada atau tidaknya kehilangan data, lalu tulis lini masa insiden dalam 24 jam.

```bash title="Jalankan diagnostik cepat kesehatan, DB, dan rasio galat"
curl -fsS http://127.0.0.1:8000/api/v1/health/ready
curl -fsS http://127.0.0.1:8000/api/v1/status
curl -fsS -H "Authorization: Bearer $METRICS_TOKEN" http://127.0.0.1:8000/metrics | grep -E '^(db_up|http_requests_total|cron_runs_total|db_pool_connections)'
```

## Mitigasi dan Rollback {#rollback}

Saat penulisan harus dihentikan sementara karena gangguan basis data atau burn 5xx berat, aktifkan mode pemeliharaan atau rollback deployment terakhir:

```bash title="Aktifkan mode pemeliharaan (menahan mutasi dengan HTTP 503 + Retry-After: 60)"
# Setel MAINTENANCE_MODE=true pada variabel lingkungan lalu restart backend:
MAINTENANCE_MODE=true

# Atau rollback image kontainer staging segera:
export IMAGE_TAG=<previous_short_sha>
docker compose -f compose.staging.yml up -d --wait
```

Endpoint kesehatan, status, metrik, autentikasi, ingesti, webhook, dan cron tetap aktif selama mode pemeliharaan. Matikan `MAINTENANCE_MODE` hanya setelah `/api/v1/health/ready` dan `db_up 1` kembali hijau.

## Jangan Lakukan Ini {#do-not-do-this}

> [!CAUTION]
> - **Jangan** me-restart backend secara membabi buta saat migrasi basis data sedang berjalan.
> - **Jangan** menempelkan token connector, cookie sesi, atau `METRICS_TOKEN` ke obrolan insiden maupun log.
> - **Jangan** menganggap counter `/metrics` dalam proses milik satu worker sebagai total global klaster multi-replika.
> - **Jangan** menandai peringatan cron macet sebagai selesai sebelum `cron_last_success_timestamp_seconds` bertambah.

## Hasil yang Diharapkan dan Mode Kegagalan {#expected-output}

Setelah mitigasi, `GET /api/v1/health/ready` mengembalikan `200`, `db_up` bernilai `1`, dan `GET /api/v1/platform/observability/summary` memastikan laju galat 5xx kembali dalam batas SLO 99.5% 30 hari (ambang burn cepat `14.4x` dan lambat `6x`).

## Catatan Keamanan, Tenant, dan Tautan Terkait {#security-and-links}

- Pemeriksaan trace terisolasi per tenant; pencarian `trace_id` lintas tenant mengembalikan `404`.
- Dokumentasi terkait: [Pemantauan](/docs/observability), [Runbook Rilis](/docs/runbooks-release), dan [Runbook Cadangan & Pemulihan](/docs/runbooks-backup-restore).
- Verifikasi sumber: `docs/runbooks/observability.md` dan `docs/runbooks/slo.md`.
