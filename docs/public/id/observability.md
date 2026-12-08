---
title: Pemantauan, Tracing & Peringatan
shortTitle: Pemantauan
summary: Log akses JSON terstruktur, trace korelasi W3C traceparent, metrik Prometheus, dan peringatan burn rate SLO.
status: implemented
owner: Tim Site Reliability Engineering
audience: SRE, operator platform, engineer on-call
lastVerifiedCommit: 877996c
---

## Tujuan dan Audiens {#purpose}

DevSecOps Hub menyediakan probe kesehatan, metrik Prometheus, log akses JSON terstruktur, dan trace korelasi W3C `traceparent` dalam proses agar operator dapat mendeteksi regresi, mengisolasi span basis data atau connector yang gagal, serta memantau error budget ketersediaan API 30 hari.

> [!NOTE]
> Metrik dan trace korelasi disimpan **per proses** di memori. Untuk deployment multi-worker atau multi-node, lakukan scrape pada setiap replika backend dan teruskan trace ke OpenTelemetry Collector eksternal.

## Prasyarat {#prerequisites}

- Backend dapat dijangkau di `http://127.0.0.1:8000` (atau staging `:8010`).
- Variabel lingkungan `METRICS_TOKEN` opsional jika Anda ingin melindungi `GET /metrics`.
- Pengguna terautentikasi dengan izin `audit:read` untuk mengakses `/api/v1/platform/observability/*`.

## Sinyal, Endpoint, dan Konfigurasi Prometheus {#signals-and-endpoints}

| Sinyal | Endpoint / Sumber | Autentikasi / Catatan |
| --- | --- | --- |
| Liveness | `GET /health`, `GET /api/v1/health/live` | Publik; melewati rate limit dan backpressure |
| Readiness | `GET /api/v1/health/ready` | Publik; menjalankan `SELECT 1` pada PostgreSQL |
| Status | `GET /api/v1/status` | Publik; versi, uptime, mode pemeliharaan, kesehatan DB |
| Metrik Prometheus | `GET /metrics` | Opsional `Authorization: Bearer <METRICS_TOKEN>` |
| Trace korelasi | `GET /api/v1/platform/observability/traces` | Perlu `audit:read`; terisolasi tenant (`404` lintas tenant) |
| Ringkasan latensi rute | `GET /api/v1/platform/observability/summary` | Perlu `audit:read`; agregat p50/p95 dan rasio 5xx |

```yaml title="Konfigurasi scrape Prometheus"
scrape_configs:
  - job_name: devsecops-hub
    metrics_path: /metrics
    authorization:
      credentials_file: /etc/prometheus/devsecops-hub-metrics-token
    static_configs:
      - targets: ["devsecops-hub-backend:8000"]
```

```bash title="Periksa kesiapan, metrik, dan ringkasan latensi tenant"
curl -fsS http://127.0.0.1:8000/api/v1/health/ready
curl -fsS -H "Authorization: Bearer $METRICS_TOKEN" http://127.0.0.1:8000/metrics | grep -E '^(db_up|http_requests_total)'
curl -fsS -b cookies.txt http://127.0.0.1:8000/api/v1/platform/observability/summary
```

## Hasil yang Diharapkan {#expected-output}

Setiap respons HTTP memantulkan header `X-Request-ID`, `Server-Timing`, dan `traceparent: 00-<trace_id>-<span_id>-01`, serta menulis satu baris JSON `app.access`:

```json title="Baris log app.access terstruktur"
{"ts":"2026-12-08T00:00:00+00:00","level":"INFO","logger":"app.access","msg":"http_request","request_id":"a1b2c3d4","method":"GET","route":"/api/v1/services","status":200,"duration_ms":12.4,"workspace_id":"ws-uuid","actor_type":"human"}
```

## Mode Kegagalan dan Pemulihan {#failure-modes}

| Peringatan / Kegagalan | Arti | Tindakan Segera |
| --- | --- | --- |
| `db_up 0` atau `/api/v1/health/ready` bukan 200 | PostgreSQL tidak terjangkau | Aktifkan `MAINTENANCE_MODE=true` bila penulisan masih masuk; ikuti [Runbook Pemantauan](/docs/runbooks-observability). |
| `DevSecOpsHubErrorBudgetFastBurn` | Laju burn error budget 14.4x terhadap SLO 99.5% 30 hari | Cari rute 5xx tertinggi pada `/api/v1/platform/observability/summary` lalu rollback bila dipicu rilis. |
| `backup_last_status 0` | Cadangan terenkripsi malam gagal | Periksa log backup lalu jalankan cadangan manual sesuai [Runbook Cadangan & Pemulihan](/docs/runbooks-backup-restore). |

## Catatan Keamanan, Tenant, dan Tautan Terkait {#security-and-links}

- Log akses serta span DB/HTTP tidak pernah mencetak header `Authorization`, cookie, parameter SQL mentah, isi SARIF, atau PII.
- `GET /api/v1/platform/observability/traces/{trace_id}` menegakkan isolasi `workspace_id` ketat dan mengembalikan `404` bagi trace milik tenant lain.
- Runbook terkait: [Runbook Pemantauan](/docs/runbooks-observability) dan [Kinerja & Kuota](/docs/performance).
- Verifikasi sumber: `docs/runbooks/observability.md` dan `backend/app/routes/observability.py`.
