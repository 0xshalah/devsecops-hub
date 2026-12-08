---
title: Pengantar
shortTitle: Pengantar
summary: Control plane keamanan fail-closed yang menyatukan SARIF 2.1.0, skor risiko EPSS/KEV, SBOM CycloneDX/SPDX, RBAC/ABAC, dan MCP.
status: implemented
owner: Tim Keamanan Platform
audience: Engineer AppSec, operator platform, developer, auditor kepatuhan, AI coding agent
lastVerifiedCommit: 510f572
---

## Tujuan dan Audiens {#purpose}

DevSecOps Hub adalah control plane keamanan fail-closed untuk tim engineering dan AppSec. Alih-alih membanjiri developer dengan output mentah dari pemindai, platform ini menyerap artefak keamanan CI terstandar, memperkaya kerentanan dengan sinyal eksploitasi nyata (FIRST EPSS dan CISA KEV), mengevaluasi policy gate rilis, dan mencatat setiap keputusan ke log audit yang bersifat append-only.

Setiap perubahan status, keputusan triase, pengecualian risiko, dan pemanggilan MCP agent melewati REST API terautentikasi (`/api/v1/*`) dengan isolasi `workspace_id` yang ketat.

- **Kontrak REST API**: `/api/v1/*` untuk ingesti SARIF/SBOM/attestation, triase berbasis risiko, pencarian SBOM, policy gate, tata kelola, dan ekspor bukti terverifikasi SHA-256.
- **Standar artefak**: SARIF 2.1.0, CycloneDX 1.4-1.7, SPDX 2.x, provenance SLSA v1.0, dan catatan attestation Sigstore Cosign v3.
- **Integrasi agent-native**: Server MCP thin-wrapper melalui Streamable HTTP dan stdio dengan token terbatasi yang di-hash SHA-256 serta tombol penghenti darurat (`MCP_ENABLED=false`).
- **Tata kelola akses**: Peran dasar (Owner, AppSec, Developer, Auditor) ditambah custom role dan kondisi ABAC per workspace dengan batas izin khusus Owner dan Segregation of Duties.

## Prasyarat {#prerequisites}

Sebelum mengintegrasikan repositori atau coding agent, pastikan Anda memiliki:

- Control plane DevSecOps Hub yang aktif (`{{ORIGIN}}`) atau stack lokal yang dijalankan melalui [Panduan Mulai Cepat](/docs/quickstart).
- Keanggotaan workspace dengan peran `AppSec` atau `Owner` untuk mengelola connector, policy gate, dan token, atau peran `Developer` untuk triase dan pemicu pemindaian.
- Akses ke runner CI Anda (Jenkins, GitHub Actions, atau GitLab CI) atau coding agent lokal yang mendukung MCP.

## Endpoint Terbaca Mesin {#machine-readable-endpoints}

AI coding agent dan skrip otomasi dapat melakukan bootstrap integrasi langsung dari endpoint publik berikut:

| Endpoint | Kegunaan | Format |
| --- | --- | --- |
| `{{ORIGIN}}/llms.txt` | Indeks dokumentasi terstruktur untuk LLM agent | `text/plain` (Markdown) |
| `{{ORIGIN}}/skill.md` | Playbook penyiapan siap eksekusi untuk MCP dan CI gate | `text/markdown` |
| `{{ORIGIN}}/docs` | Dokumentasi dwibahasa interaktif untuk manusia dan agent | HTML + Salin Markdown |
| `{{ORIGIN}}/status` | Halaman status kesehatan layanan dan komponen publik | HTML |

Verifikasi endpoint kesiapan control plane dari terminal sebelum menjalankan perintah ingesti:

```bash title="Periksa kesiapan dan status control plane"
curl -fsS http://127.0.0.1:8000/api/v1/health/ready
curl -fsS http://127.0.0.1:8000/api/v1/status
```

## Hasil yang Diharapkan {#expected-output}

Kedua endpoint mengembalikan HTTP `200` dengan JSON yang mengonfirmasi kesiapan basis data dan uptime:

```json title="Respons status sehat"
{
  "status": "ok",
  "maintenance_mode": false,
  "components": {
    "database": "ok"
  }
}
```

## Mode Kegagalan dan Pemulihan {#failure-modes}

| Gejala | Kemungkinan Penyebab | Langkah Pemulihan |
| --- | --- | --- |
| `503 Service Unavailable` dengan `Retry-After: 60` | `MAINTENANCE_MODE=true` atau backpressure permintaan aktif | Periksa [Runbook Pemantauan](/docs/runbooks-observability) dan tunggu jendela pemeliharaan selesai. |
| `401 Unauthorized` pada panggilan API | Cookie sesi kedaluwarsa atau token `dsh_mcp_` dicabut | Masuk ulang melalui `/login` atau buat token baru di `/dashboard/mcp-tokens`. |
| `404 Not Found` untuk ID sumber daya yang valid | Sumber daya milik workspace lain (anti-BOLA) | Beralih workspace melalui `POST /api/v1/auth/switch-workspace` atau periksa ikatan workspace token. |

## Catatan Keamanan, Tenant, dan Tautan Terkait {#security-and-links}

- Seluruh sumber daya tenant diisolasi ketat menurut `workspace_id`; pencarian lintas tenant mengembalikan `404`, bukan `403`, agar keberadaan data tidak bocor.
- Halaman `/docs` publik tidak pernah menampilkan kredensial internal, hostname privat, atau data pelanggan.
- Langkah berikutnya: baca [Arsitektur](/docs/architecture), [Panduan Mulai Cepat](/docs/quickstart), [Hubungkan Coding Agent](/docs/connect-coding-agent), dan [RBAC & Bukti Audit](/docs/rbac-audit-evidence).
- Verifikasi sumber: `docs/capstone/architecture.md` dan `docs/security/asvs-5-mapping.md`.
