---
title: Identitas, TOTP MFA, SCIM 2.0 & Break-Glass
shortTitle: Identitas, MFA & SCIM
summary: MFA TOTP RFC 6238 dengan step-up auth, provisi pengguna/grup SCIM 2.0, kewajiban SSO, service account, dan akses break-glass.
status: implemented
owner: Tim Keamanan Identitas & Akses
audience: Administrator identitas, Owner workspace, auditor keamanan
lastVerifiedCommit: 877996c
---

## Tujuan dan Audiens {#purpose}

DevSecOps Hub menyediakan kendali identitas tingkat enterprise di atas autentikasi workspace: autentikasi multifaktor TOTP RFC 6238 dengan kode pemulihan sekali pakai dan verifikasi step-up, provisi pengguna dan grup SCIM 2.0 disertai pencabutan sesi seketika saat deprovision, penegakan SSO workspace, service account yang dapat diputar, serta elevasi break-glass berkendali ganda.

## Prasyarat {#prerequisites}

- Izin `Owner` workspace untuk mengelola token SCIM, penegakan SSO, service account, dan persetujuan break-glass.
- Aplikasi autentikator yang mendukung kode TOTP RFC 6238 6 digit berjendela 30 detik untuk pendaftaran MFA.
- IdP workspace (atau klien SCIM 2.0) yang mengirim permintaan terautentikasi Bearer ke `/api/v1/scim/v2/*`.

## Endpoint dan Alur Operasional {#identity-endpoints}

| Kapabilitas | Metode & Path | Izin | Perilaku |
| --- | --- | --- | --- |
| Status & daftar MFA | `GET /api/v1/auth/mfa/status`, `POST /api/v1/auth/mfa/enroll` | `profile:self` | Membuat benih TOTP terenkripsi AES-256-GCM dan kode pemulihan sekali pakai ber-hash |
| Verifikasi & step-up MFA | `POST /api/v1/auth/mfa/verify`, `POST /api/v1/auth/mfa/step-up` | `profile:self` | Mengaktifkan MFA (anti-replay `last_used_step`) dan menerbitkan JWT step-up berumur pendek |
| Pengguna & grup SCIM 2.0 | `GET/POST/PATCH/DELETE /api/v1/scim/v2/Users` & `/Groups` | Token Bearer SCIM | Memprovisi atau memperbarui pengguna workspace serta mencabut sesi aktif saat `DELETE` |
| Service account | `POST /api/v1/service-accounts`, `POST /api/v1/service-accounts/{id}/rotate` | `members:write` | Kredensial non-manusia terbatasi, berbatas waktu, dan dapat diputar |
| Akses break-glass | `POST /api/v1/break-glass/request`, `/activate`, `/{id}/revoke` | Persetujuan ganda | Elevasi Owner berbatas waktu yang tercatat di `audit_logs` |

```bash title="Daftarkan TOTP MFA dan minta token step-up untuk aksi Owner sensitif"
curl -fsS -X POST -b cookies.txt "{{ORIGIN}}/api/v1/auth/mfa/enroll"

curl -fsS -X POST -b cookies.txt -H "Content-Type: application/json" \
  "{{ORIGIN}}/api/v1/auth/mfa/step-up" \
  -d '{"code":"123456"}'
```

```bash title="Provisi pengguna melalui SCIM 2.0"
curl -fsS -X POST "{{ORIGIN}}/api/v1/scim/v2/Users" \
  -H "Authorization: Bearer $SCIM_BEARER_TOKEN" \
  -H "Content-Type: application/scim+json" \
  -d '{"userName":"engineer@example.com","active":true,"name":{"formatted":"Security Engineer"}}'
```

## Hasil yang Diharapkan {#expected-output}

- Saat MFA aktif, `POST /api/v1/auth/login` mengembalikan tantangan MFA tanpa menyetel cookie sesi sampai `POST /api/v1/auth/mfa/login-verify` berhasil.
- Mutasi sensitif (`POST /api/v1/records/bulk-purge`, `PATCH /api/v1/members/{id}`, `POST /api/v1/workspaces/{id}/transfer-owner`) mewajibkan token step-up terbaru jika pemanggil mengaktifkan MFA, dan mengembalikan `403` dengan header `X-Step-Up-Required: true` apabila tidak dipenuhi.
- `DELETE /api/v1/scim/v2/Users/{id}` menonaktifkan pengguna serta langsung mencabut seluruh sesi aktifnya.

## Mode Kegagalan dan Pemulihan {#failure-modes}

| Gejala | Penyebab | Pemulihan |
| --- | --- | --- |
| `403` dengan `X-Step-Up-Required: true` | Token step-up tidak ada atau kedaluwarsa pada mutasi sensitif | Panggil `POST /api/v1/auth/mfa/step-up` dengan kode TOTP baru lalu ulangi. |
| Kode TOTP ditolak meski angkanya sesuai | Kode jendela 30 detik yang sama dipakai ulang (`last_used_step`) atau jam meleset | Tunggu jendela 30 detik berikutnya atau gunakan satu kode pemulihan sekali pakai. |
| Login kata sandi lokal mengembalikan `403` | Penegakan SSO workspace sedang aktif | Masuk melalui penyedia SSO terdaftar; login kata sandi memang diblokir. |

## Catatan Keamanan, Tenant, dan Tautan Terkait {#security-and-links}

- Rahasia TOTP dienkripsi saat istirahat memakai AES-256-GCM; kode pemulihan dan token SCIM hanya disimpan sebagai hash SHA-256.
- Inventaris perangkat/sesi dan pencabutan seluruh sesi tersedia di `/api/v1/profile/sessions` serta `POST /api/v1/auth/logout-all`.
- Panduan terkait: [RBAC & Bukti Audit](/docs/rbac-audit-evidence), [Tata Kelola Data](/docs/data-governance), dan [Jaminan Keamanan](/docs/security-assurance).
- Verifikasi sumber: `backend/app/routes/mfa.py`, `backend/app/routes/scim.py`, dan `backend/app/routes/service_accounts.py`.
