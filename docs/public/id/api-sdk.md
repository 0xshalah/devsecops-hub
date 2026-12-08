---
title: Kontrak REST API v1 & SDK
shortTitle: API & SDK
summary: Kontrak stabil /api/v1/* lengkap dengan mode autentikasi, izin, skema request/response, kode galat, dan contoh curl/SDK.
status: implemented
owner: Rekayasa API & Platform
audience: Developer backend, engineer otomasi, integrator
lastVerifiedCommit: 877996c
---

## Tujuan dan Audiens {#purpose}

`/api/v1` adalah antarmuka kanonis bagi antarmuka web, pipeline CI, server MCP, dan skrip otomasi khusus. Penambahan kolom respons bersifat kompatibel ke belakang; perubahan yang memutus kontrak memerlukan prefiks versi mayor baru.

> [!NOTE]
> Paginasi memakai offset (`page`, `page_size`) untuk temuan dan scan run. Respons galat saat ini memakai format FastAPI `{"detail": ...}` (string atau daftar validasi); amplop galat terpadu tercatat sebagai peningkatan Wave 4 berikutnya.

## Prasyarat {#prerequisites}

- Cookie sesi terautentikasi (browser) ATAU token Bearer terbatasi (`Authorization: Bearer dsh_mcp_...` atau token service account).
- URL dasar API (`{{ORIGIN}}` atau `http://127.0.0.1:8000`).

## Referensi Endpoint Inti dan Skema {#endpoint-contract}

| Metode | Path | Izin Wajib | Kegunaan |
| --- | --- | --- | --- |
| `GET` | `/api/v1/status` | Publik | Versi control plane, uptime, mode pemeliharaan, status DB |
| `POST` | `/api/v1/ingest/sarif` | `scans:trigger` | Menyerap SARIF 2.1.0 memakai `service_name` dan mengevaluasi Policy Gates |
| `GET` | `/api/v1/findings` | `findings:read` | Mengambil temuan prioritas RBVM (`status`, `kev_only`, `sla_overdue`, `page`, `page_size`) |
| `PATCH` | `/api/v1/findings/{finding_id}/triage` | `findings:triage_fix` atau `findings:triage_risk` | Memperbarui status triase dengan alasan wajib dan log audit |
| `GET` | `/api/v1/sbom/search` | `sbom:read` | Mencari paket, PURL, dan CVE pada seluruh SBOM workspace |
| `GET` | `/api/v1/evidence/export` | `evidence:export` | Mengekspor laporan bukti Markdown atau PDF terverifikasi SHA-256 |

### Skema Permintaan dan Respons (`PATCH /api/v1/findings/{finding_id}/triage`)

```json title="Skema permintaan (mutasi triase)"
{
  "status": "in_progress",
  "triage_reason": "Upgrading vulnerable library in PR #412",
  "expires_at": null
}
```

```json title="Skema respons (200 OK)"
{
  "id": "finding-uuid",
  "status": "in_progress",
  "triage_reason": "Upgrading vulnerable library in PR #412",
  "updated_at": "2026-12-08T12:00:00Z"
}
```

### Contoh Curl dan SDK

```bash title="Contoh curl terautentikasi (ambil temuan KEV terbuka)"
curl -fsS "{{ORIGIN}}/api/v1/findings?status=open&kev_only=true&page=1&page_size=25" \
  -H "Authorization: Bearer $DEVSECOPS_HUB_TOKEN" \
  -H "Accept: application/json"
```

```python title="Contoh klien Python SDK"
from sdk.python.devsecops_hub import Client

client = Client("http://127.0.0.1:8000")
print(client.status())
```

## Hasil yang Diharapkan {#expected-output}

Permintaan yang berhasil mengembalikan HTTP `200` (atau `201`/`202` untuk pembuatan dan tugas asinkron) disertai header `X-Request-ID`, `Server-Timing`, dan `traceparent`.

## Kode Galat dan Pemulihan {#failure-modes}

| Kode Status | Arti | Pemulihan |
| --- | --- | --- |
| `401 Unauthorized` | Kredensial hilang, kedaluwarsa, dicabut, atau tanda tangan HMAC tidak sah | Segarkan sesi atau putar token; periksa selisih jam (`+/- 300s`). |
| `403 Forbidden` | Izin tidak cukup, pelanggaran SoD, atau `X-Step-Up-Required: true` | Periksa izin peran/cakupan atau selesaikan step-up MFA. |
| `404 Not Found` | Sumber daya tidak ada atau milik workspace lain (anti-BOLA) | Pastikan UUID sumber daya dan konteks workspace aktif. |
| `409 Conflict` | Duplikat `X-DSH-Delivery-Id` atau legal hold aktif memblokir penghapusan | Buat UUID pengiriman baru atau lepas legal hold. |
| `422 Unprocessable Entity` | Validasi skema gagal (`extra="forbid"` menolak kolom tak dikenal) | Perbaiki kunci payload sesuai skema terdokumentasi. |
| `429 Too Many Requests` | Rate limit per tenant (`1200/60s`) atau per token (`300/60s`) tercapai | Tunggu selama `Retry-After` detik sebelum mencoba lagi. |
| `503 Service Unavailable` | `MAINTENANCE_MODE=true` atau backpressure worker (`>256` aktif) | Coba ulang dengan exponential backoff setelah `Retry-After`. |

## Catatan Keamanan, Tenant, dan Tautan Terkait {#security-and-links}

- Hanya `/api/v1/ingest/sarif` yang idempoten lewat `(connector, external_run_id, commit, scanner)` dan `X-DSH-Delivery-Id`; jangan mengulang mutasi lain secara otomatis tanpa pemeriksaan.
- Seluruh model input Pydantic menolak kolom tidak dikenal (`extra="forbid"`) untuk mencegah mass assignment.
- Panduan terkait: [Policy Gate CI/CD](/docs/ci-policy-gate), [Hubungkan Coding Agent](/docs/connect-coding-agent), dan [Kinerja & Kuota](/docs/performance).
- Verifikasi sumber: `docs/api/versioning.md` dan `backend/app/main.py`.
