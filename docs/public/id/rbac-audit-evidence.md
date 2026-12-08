---
title: RBAC, Custom Roles/ABAC & Bukti Audit
shortTitle: RBAC & Bukti Audit
summary: Tegakkan peran dasar, custom role dengan kondisi ABAC, batas izin khusus Owner, Segregation of Duties, dan paket bukti SHA-256.
status: implemented
owner: Tim Tata Kelola Keamanan
audience: Owner workspace, pimpinan AppSec, auditor kepatuhan
lastVerifiedCommit: 877996c
---

## Tujuan dan Audiens {#purpose}

DevSecOps Hub menerapkan otorisasi deny-by-default lintas workspace multi-tenant memakai empat peran dasar bawaan ditambah **custom role dan kondisi ABAC** per workspace (`backend/app/core/rbac.py`, `backend/app/routes/roles.py`). Auditor dan Owner juga dapat mengekspor paket kepatuhan Markdown atau PDF yang terverifikasi SHA-256.

## Prasyarat {#prerequisites}

- Peran `Owner` workspace untuk membuat atau mengubah custom role (`POST /api/v1/roles`) serta memperbarui peran anggota (`PATCH /api/v1/members/{member_id}`).
- Header step-up MFA saat mengubah keanggotaan atau membersihkan data permanen apabila MFA aktif pada akun Anda (lihat [Identitas, MFA & SCIM](/docs/identity-mfa-scim)).
- Izin `evidence:export` (`Owner`, `AppSec`, `Auditor`, atau custom role yang diberi izin) untuk membuat paket bukti.

## Peran Dasar, Custom Roles, dan Batas Izin ABAC {#rbac-matrix}

Peran dasar bawaan mencakup pola operasional umum:

| Peran Dasar | Temuan & Triase | Risk Acceptance / False Positive | Connector, Kebijakan & Token MCP | Audit & Ekspor Bukti |
| --- | --- | --- | --- | --- |
| `Owner` | Baca/tulis penuh | Menyetujui dan mencabut | Administrasi workspace dan pengaturan keamanan penuh | Baca log dan ekspor MD/PDF |
| `AppSec` | Baca/tulis penuh | Menyetujui dan mencabut | Kelola connector, kebijakan, dan token MCP | Baca log dan ekspor MD/PDF |
| `Developer` | Baca dan usulkan `in_progress`/`resolved` | Diblokir (Segregation of Duties) | Akses baca saja | Tidak ada ekspor admin audit |
| `Auditor` | Baca saja | Diblokir (baca saja) | Baca saja | Baca log audit penuh dan ekspor MD/PDF |

### Custom Roles dan Kondisi ABAC

Owner workspace dapat membuat custom role (`custom:<slug>`) dengan daftar izin eksplisit dan kondisi berbasis atribut (`conditions_json`, misalnya membatasi akses berdasarkan tingkat paparan layanan). Tiga izin tetap dikunci khusus bagi `Owner` (batas `OWNER_ONLY_PERMISSIONS`) dan tidak pernah boleh diberikan ke custom role:

- `settings:write_security`
- `members:write`
- `records:purge`

```bash title="Buat custom role workspace dan ekspor paket bukti SHA-256"
curl -fsS -X POST "{{ORIGIN}}/api/v1/roles" \
  -H "Content-Type: application/json" \
  -b cookies.txt \
  -d '{"slug":"triage-lead","name":"Triage Lead","permissions":["findings:read","findings:triage_fix","scans:read"]}'

curl -fsS -b cookies.txt \
  "{{ORIGIN}}/api/v1/evidence/export?format=markdown&window=30d" \
  -o evidence-30d.md
```

## Paket Bukti Terverifikasi SHA-256 {#evidence-export}

Pengguna berizin dapat membuat paket bukti secara sinkron maupun asinkron (`POST /api/v1/evidence/export/async`) dari `/dashboard/evidence` atau lewat jadwal otomatis (`/api/v1/evidence/schedules`). Setiap ekspor mencakup KPI eksekutif, postur KEV aktif, keputusan policy gate, alasan risk acceptance, ringkasan SBOM/attestation, penyamaran PII, dan digest integritas SHA-256 deterministik.

## Hasil yang Diharapkan {#expected-output}

- `POST /api/v1/roles` mengembalikan HTTP `201` berisi peran baru dan mencatat `custom_role.created` di `audit_logs`.
- Percobaan menyertakan `members:write`, `settings:write_security`, atau `records:purge` pada custom role ditolak dengan HTTP `403`.
- Menghapus custom role yang masih dipakai anggota aktif ditolak dengan HTTP `409 Conflict`.

## Mode Kegagalan dan Pemulihan {#failure-modes}

| Kode HTTP | Penyebab | Pemulihan |
| --- | --- | --- |
| `403` dengan `X-Step-Up-Required: true` | Owner bermetode MFA mengubah keanggotaan tanpa token step-up terbaru | Selesaikan `POST /api/v1/auth/mfa/step-up` lalu ulangi dengan header step-up. |
| `403 Forbidden` pada `risk_accepted` | Developer atau MCP agent mencoba menyetujui waiver (Segregation of Duties) | Eskalasikankan persetujuan waiver ke AppSec atau Owner manusia. |
| `409 Conflict` saat menghapus custom role | Masih ada anggota workspace yang memakai `custom:<slug>` | Pindahkan peran anggota terkait melalui `PATCH /api/v1/members/{member_id}` terlebih dahulu. |

## Catatan Keamanan, Tenant, dan Tautan Terkait {#security-and-links}

- `audit_logs` bersifat append-only, tidak pernah masuk Trash soft-delete, dan disimpan minimal 365 hari.
- Ekspor bukti keluar secara otomatis menyamarkan alamat email, token, dan pola PII yang terdeteksi.
- Panduan terkait: [Identitas, MFA & SCIM](/docs/identity-mfa-scim), [Tata Kelola Data](/docs/data-governance), dan [Jaminan Keamanan](/docs/security-assurance).
- Verifikasi sumber: `backend/app/core/rbac.py`, `backend/app/routes/roles.py`, dan `backend/app/routes/evidence.py`.
