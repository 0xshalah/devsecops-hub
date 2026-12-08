---
title: Tingkat Paket, Kapasitas & Batasan Penagihan
shortTitle: Komersial & Kapasitas
summary: Tingkat paket workspace, model kapasitas dan biaya infrastruktur skala 100 ribu temuan, serta batasan integrasi penagihan.
status: partial
owner: Produk & Operasi Platform
audience: Pimpinan engineering, pengadaan, Owner workspace
lastVerifiedCommit: 510f572
---

## Tujuan dan Audiens {#purpose}

Halaman ini mendokumentasikan tingkat paket workspace, kontrol kuota, dan model ukuran infrastruktur terukur untuk menjalankan DevSecOps Hub pada skala kecil, standar, maupun enterprise, beserta pernyataan jujur mengenai otomasi penagihan yang belum diaktifkan.

> [!WARNING]
> **Transparansi status (`partial`)**: Tingkat paket workspace (`free`, `team`, `enterprise`), penegakan kuota (`services_limit`, `findings_limit`, `retention_days`), dan meteran penggunaan langsung (`/api/v1/platform/usage`) sudah **diimplementasikan**. Pembayaran eksternal otomatis, faktur, dan penagihan kartu mandiri (webhook Stripe/Razorpay) **belum diimplementasikan** pada rilis ini (cakupan Wave 4).

## Prasyarat {#prerequisites}

- Peran `Owner` workspace untuk melihat atau menyesuaikan entitlements paket melalui `/api/v1/platform/entitlements`.
- Akses ke metrik infrastruktur (`docs/runbooks/performance.md`) untuk perencanaan kapasitas.

## Tingkat Kapasitas dan Estimasi Biaya Infrastruktur {#sizing-tiers}

Diturunkan dari benchmark PostgreSQL 100 layanan / 100.000 temuan (`findings` p95 `147 ms`, `services` p95 `129 ms`, `overview` p95 `483 ms`):

| Tingkat | Layanan | Temuan | Replika API | Replika Worker | Spesifikasi PostgreSQL | Estimasi Bulanan |
| --- | --- | --- | --- | --- | --- | --- |
| Kecil (`free`) | `10` | `10,000` | `1` (1 vCPU / 1 GB) | `1` (0.5 vCPU / 512 MB) | 1 vCPU / 2 GB RAM / 20 GB SSD | `$35` |
| Standar (`team`) | `100` | `100,000` | `2` (2 vCPU / 2 GB) | `1` (1 vCPU / 1 GB) | 2 vCPU / 4 GB RAM / 50 GB SSD | `$115` |
| Enterprise | `1,000` | `1,000,000` | `4` (2 vCPU / 4 GB) | `2` (1 vCPU / 2 GB) | 4 vCPU / 16 GB RAM / 250 GB SSD | `$420` |

### Periksa atau Perbarui Batas Paket Workspace

```bash title="Ambil paket workspace saat ini dan ubah entitlements sebagai Owner"
curl -fsS -b cookies.txt "{{ORIGIN}}/api/v1/platform/entitlements"

curl -fsS -X PATCH -b cookies.txt -H "Content-Type: application/json" \
  "{{ORIGIN}}/api/v1/platform/entitlements" \
  -d '{"plan":"team","services_limit":100,"findings_limit":100000,"retention_days":90}'
```

## Hasil yang Diharapkan {#expected-output}

`PATCH /api/v1/platform/entitlements` mengembalikan HTTP `200` berisi batas terbaru, menulis catatan audit permanen, dan langsung memberlakukan kuota baru pada `/api/v1/platform/usage` serta `/api/v1/ingest/sarif`.

## Mode Kegagalan dan Pemulihan {#failure-modes}

| Kegagalan | Penyebab | Pemulihan |
| --- | --- | --- |
| Pengguna non-Owner mendapat `403` saat mengubah entitlements | Memerlukan izin `settings:write_security` (khusus `Owner`) | Minta Owner workspace melakukan pembaruan entitlements. |
| Biaya penyimpanan naik lebih cepat dari rencana | Arsip SARIF mentah berukuran besar disimpan terlalu lama | Turunkan `raw_sarif_retention_days` (bawaan `90`) dan pastikan cron retensi terjadwal berjalan. |

## Catatan Keamanan, Tenant, dan Tautan Terkait {#security-and-links}

- Batas paket memisahkan pemakaian sumber daya per `workspace_id`, melengkapi rate limit API per tenant (`1200` permintaan / `60s`).
- Panduan terkait: [Platform & Entitlements](/docs/platform-entitlements), [Kinerja & Kuota](/docs/performance), dan [Tata Kelola Data](/docs/data-governance).
- Verifikasi sumber: `backend/app/routes/platform.py` dan `docs/runbooks/performance.md`.
