---
title: Tata Kelola Data, Legal Hold, DSAR & Retensi
shortTitle: Tata Kelola Data
summary: Inventaris data tabel, prioritas legal hold atas retensi/pembersihan, sertifikat ekspor/hapus DSAR, dan penyamaran PII keluar.
status: implemented
owner: Rekayasa Privasi & Kepatuhan
audience: Petugas kepatuhan, tim hukum, Owner workspace, auditor
lastVerifiedCommit: 510f572
---

## Tujuan dan Audiens {#purpose}

DevSecOps Hub menegakkan kontrol siklus hidup data yang dapat diaudit di seluruh tabel workspace dan bucket SARIF: klasifikasi dan jadwal retensi terdokumentasi, legal hold workspace yang menunda retensi maupun pembersihan otomatis, alur ekspor dan penghapusan DSAR ala GDPR disertai sertifikat penghapusan, serta penyamaran PII keluar di log, notifikasi, dan laporan bukti.

## Prasyarat {#prerequisites}

- Peran `Owner` workspace atau izin `settings:write_security` untuk membuat maupun melepas legal hold serta menjalankan ekspor/hapus DSAR.
- Verifikasi step-up MFA ketika menjalankan pembersihan permanen apabila MFA aktif.

## Kendali Siklus Hidup Data dan Endpoint {#governance-endpoints}

| Kendali | Endpoint | Perilaku |
| --- | --- | --- |
| Daftar / buat legal hold | `GET /api/v1/platform/legal-holds`, `POST /api/v1/platform/legal-holds` | Menempatkan catatan workspace di bawah penahanan preservasi aktif |
| Lepas legal hold | `POST /api/v1/platform/legal-holds/{hold_id}/release` | Mencabut penahanan preservasi dan mencatat peristiwa audit |
| Ekspor DSAR | `POST /api/v1/platform/dsar/export` | Mengekspor data pengguna atau workspace terlingkup tenant dalam JSON terstruktur |
| Hapus DSAR | `POST /api/v1/platform/dsar/delete` | Menjalankan penghapusan terlingkup dan mengembalikan sertifikat penghapusan ber-hash |
| Trash soft-delete & purge | `GET /api/v1/trash`, `POST /api/v1/records/bulk-restore`, `POST /api/v1/records/bulk-purge` | Masa tenggang soft-delete 30 hari; diblokir selama legal hold aktif |
| Pembersihan retensi SARIF | `POST /api/v1/settings/retention/run` | Memangkas SARIF mentah lebih lama dari `raw_sarif_retention_days` (bawaan 90 hari) kecuali ditahan |

```bash title="Aktifkan legal hold dan jalankan ekspor DSAR"
curl -fsS -X POST -b cookies.txt -H "Content-Type: application/json" \
  "{{ORIGIN}}/api/v1/platform/legal-holds" \
  -d '{"name":"Incident 2026-Q4 Preservation","reason":"Pending external audit review"}'

curl -fsS -X POST -b cookies.txt -H "Content-Type: application/json" \
  "{{ORIGIN}}/api/v1/platform/dsar/export" \
  -d '{"subject_email":"user@example.com"}'
```

## Hasil yang Diharapkan {#expected-output}

- Selama ada legal hold aktif pada suatu workspace, `POST /api/v1/settings/retention/run`, `POST /api/v1/trash/purge-expired`, dan `POST /api/v1/records/bulk-purge` menolak menghapus data yang ditahan serta mencatat keputusan preservasi.
- `POST /api/v1/platform/dsar/delete` mengembalikan sertifikat penghapusan berisi cakupan, stempel waktu, jumlah baris terdampak, dan digest SHA-256 (serta menolak penghapusan jika terblokir legal hold aktif).

## Mode Kegagalan dan Pemulihan {#failure-modes}

| Kode HTTP | Penyebab | Pemulihan |
| --- | --- | --- |
| `409 Conflict` saat purge atau hapus DSAR | Legal hold aktif melindungi workspace | Pastikan izin hukum lalu lepas hold melalui `POST /api/v1/platform/legal-holds/{hold_id}/release` terlebih dahulu. |
| Tes CI `test_data_inventory.py` gagal | Tabel SQLAlchemy baru ditambahkan tanpa memperbarui `docs/compliance/data-inventory.md` | Dokumentasikan pemilik, klasifikasi, retensi, dan dasar hukum di `docs/compliance/data-inventory.md`. |
| PII terdeteksi pada pemeriksaan log | Input pengguna mentah dicatat di luar `JsonLogFormatter` | Alirkan logging lewat `app.core.pii_redaction` dan verifikasi dengan `tests/test_pii_redaction.py`. |

## Catatan Keamanan, Tenant, dan Tautan Terkait {#security-and-links}

- `audit_logs` tidak dapat diubah, tidak masuk Trash soft-delete, dan disimpan minimal 365 hari.
- Seluruh 35 tabel SQLAlchemy plus `auth.users`, `realtime.*`, dan `storage:sarif-archives` diaudit terus-menerus terhadap `docs/compliance/data-inventory.md` di CI.
- Panduan terkait: [RBAC & Bukti Audit](/docs/rbac-audit-evidence), [Cadangan & DR](/docs/backup-dr), dan [Platform & Entitlements](/docs/platform-entitlements).
- Verifikasi sumber: `docs/compliance/data-inventory.md`, `backend/app/routes/dsar.py`, dan `backend/app/routes/platform.py`.
