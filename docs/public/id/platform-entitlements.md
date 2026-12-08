---
title: Workspace, Kuota & Entitlements Platform
shortTitle: Platform & Entitlements
summary: Kelola workspace multi-tenant, kuota layanan dan temuan, entitlements paket, meteran penggunaan, dan siklus soft-delete.
status: implemented
owner: Tim Inti Platform
audience: Owner workspace, administrator platform, operator kapasitas
lastVerifiedCommit: 510f572
---

## Tujuan dan Audiens {#purpose}

Setiap sumber daya di DevSecOps Hub dimiliki oleh satu workspace terisolasi (`workspace_id`). Administrator platform dan Owner workspace menggunakan `/dashboard/platform` serta `/dashboard/workspaces` untuk memantau meteran pemakaian langsung, menegakkan kuota layanan dan temuan, mengatur masa retensi, memindahkan kepemilikan, dan mengelola entitlements workspace.

## Prasyarat {#prerequisites}

- Sesi workspace terautentikasi dengan izin `settings:read` untuk melihat entitlements dan pemakaian, atau `Owner` (`settings:write_security`) untuk mengubah batas paket maupun memindahkan kepemilikan.
- Verifikasi step-up MFA ketika memindahkan kepemilikan (`POST /api/v1/workspaces/{id}/transfer-owner`) bila MFA aktif.

## Endpoint Workspace dan Entitlements {#entitlement-endpoints}

| Kapabilitas | Metode & Path | Izin | Kegunaan |
| --- | --- | --- | --- |
| Baca entitlements | `GET /api/v1/platform/entitlements` | `settings:read` | Melihat tingkat paket, batas layanan, batas temuan, dan hari retensi |
| Ubah entitlements | `PATCH /api/v1/platform/entitlements` | `settings:write_security` | Menyesuaikan batas workspace dan kebijakan retensi |
| Meteran pemakaian | `GET /api/v1/platform/usage` | `settings:read` | Melihat jumlah layanan, temuan, scan run, dan penyimpanan dibanding batas |
| Siklus workspace | `GET/POST /api/v1/workspaces`, `POST /api/v1/workspaces/{id}/restore` | Terautentikasi / Owner | Membuat, berpindah, soft-delete (tenggang 30 hari), atau memulihkan workspace |
| Pindah kepemilikan | `POST /api/v1/workspaces/{id}/transfer-owner` | `Owner` (+ step-up MFA) | Pemindahan kepemilikan atomik disertai catatan audit |

```bash title="Periksa entitlements workspace dan pemakaian kuota langsung"
curl -fsS -b cookies.txt "{{ORIGIN}}/api/v1/platform/entitlements"
curl -fsS -b cookies.txt "{{ORIGIN}}/api/v1/platform/usage"
```

## Hasil yang Diharapkan {#expected-output}

`/api/v1/platform/usage` mengembalikan hitungan langsung bersama batas aktif, dan `/api/v1/ingest/sarif` menjalankan `enforce_finding_quota(db, ctx.workspace_id)` sebelum menerima temuan baru.

```json title="Contoh respons meteran pemakaian"
{
  "plan": "team",
  "services_used": 12,
  "services_limit": 100,
  "findings_used": 438,
  "findings_limit": 100000
}
```

## Mode Kegagalan dan Pemulihan {#failure-modes}

| Kode HTTP | Penyebab | Pemulihan |
| --- | --- | --- |
| `402` atau `429` pada ingesti SARIF | Workspace melampaui batas `findings_limit` | Arsipkan atau selesaikan temuan lama, atau tingkatkan entitlements melalui `PATCH /api/v1/platform/entitlements`. |
| `409 Conflict` saat menghapus workspace | Terdapat legal hold aktif pada workspace | Lepas legal hold di `/dashboard/platform` sebelum menghapus. |
| `403` pada pemindahan kepemilikan | Pemanggil bukan `Owner` aktif atau belum step-up MFA | Pastikan peran Owner aktif dan selesaikan `POST /api/v1/auth/mfa/step-up`. |

## Catatan Keamanan, Tenant, dan Tautan Terkait {#security-and-links}

- Workspace yang di-soft-delete masih dapat dipulihkan selama 30 hari lewat `POST /api/v1/workspaces/{id}/restore` kecuali telah dibersihkan setelah masa tenggang berakhir.
- Perpindahan antar-workspace memvalidasi keanggotaan di sisi server (`POST /api/v1/auth/switch-workspace`).
- Panduan terkait: [Tata Kelola Data](/docs/data-governance), [Komersial & Kapasitas](/docs/commercial), dan [RBAC & Bukti Audit](/docs/rbac-audit-evidence).
- Verifikasi sumber: `backend/app/routes/platform.py` dan `backend/app/routes/workspaces.py`.
