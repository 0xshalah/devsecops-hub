---
title: Tata Kelola AI & MCP serta Kill Switch
shortTitle: Tata Kelola AI & MCP
summary: Tegakkan arsitektur MCP thin-wrapper, token Bearer terbatasi, pagar Segregation of Duties, dan kill switch MCP instan.
status: implemented
owner: Tim Tata Kelola Keamanan AI
audience: Pimpinan AppSec, Owner workspace, tim keamanan platform
lastVerifiedCommit: 877996c
---

## Tujuan dan Audiens {#purpose}

AI coding agent mempercepat perbaikan kerentanan saat dapat membaca temuan prioritas dan paparan SBOM secara langsung, namun akses agent tanpa batas menimbulkan risiko tata kelola yang besar. DevSecOps Hub menegakkan hak istimewa minimal, Segregation of Duties, rate limit per token, dan kill switch global bagi seluruh trafik MCP.

## Prasyarat {#prerequisites}

- Peran `Owner` atau `AppSec` workspace untuk menerbitkan atau mencabut massal token MCP di `/dashboard/mcp-tokens`.
- Akses konfigurasi variabel lingkungan backend (`MCP_ENABLED`) untuk mengoperasikan kill switch darurat.

## Kendali Tata Kelola dan Matriks Cakupan {#mcp-governance-controls}

Setiap token `dsh_mcp_...` disimpan sebagai hash SHA-256, terikat ke satu `workspace_id`, dibatasi pada cakupan eksplisit, dan tunduk pada `TOKEN_RATE_LIMIT_REQUESTS` (`300` permintaan / `60s`).

| Cakupan MCP | Izin Backend yang Diberikan | Aksi Diizinkan | Dilarang Keras |
| --- | --- | --- | --- |
| `mcp:read` | `metrics:read`, `findings:read`, `scans:read`, `sbom:read`, `policies:read` | Membaca KPI, temuan, SBOM, scan run | Segala bentuk penulisan atau mutasi |
| `mcp:trigger` | `scans:trigger` | Memicu pemindaian scan-only (`DEPLOY=false`) | Deploy produksi atau perubahan connector |
| `mcp:triage_propose` | `findings:triage_fix` | Mengusulkan `in_progress` atau `resolved` dengan alasan | Pengecualian `risk_accepted` dan `false_positive` |

### Kill Switch Darurat MCP dan Pencabutan Massal Token

Untuk menghentikan seluruh trafik MCP agent seketika di seluruh control plane, setel `MCP_ENABLED=false` pada backend (`backend/app/core/auth.py` memeriksa `settings.mcp_enabled` sebelum memproses token Bearer `dsh_mcp_` apa pun):

```bash title="Aktifkan kill switch MCP global atau cabut token workspace secara massal"
# Kill switch darurat global (env backend + restart):
MCP_ENABLED=false

# Pencabutan massal per workspace lewat API:
curl -fsS -X POST -b cookies.txt -H "Content-Type: application/json" \
  "{{ORIGIN}}/api/v1/mcp-tokens/bulk-revoke" \
  -d '{"token_ids":["<TOKEN_ID_1>","<TOKEN_ID_2>"]}'
```

## Hasil yang Diharapkan {#expected-output}

- Saat `MCP_ENABLED=false`, setiap permintaan `dsh_mcp_` langsung ditolak dengan HTTP `401`/`403`, sementara sesi browser manusia dan probe kesehatan CI tetap berjalan normal.
- Saat agent memanggil `propose_finding_triage` dengan `status="risk_accepted"` atau `"false_positive"`, baik `mcp/server.py` maupun lapisan RBAC FastAPI menolaknya.

## Mode Kegagalan dan Pemulihan {#failure-modes}

| Skenario | Perilaku Teramati | Pemulihan Operator |
| --- | --- | --- |
| Workstation developer dengan `DEVSECOPS_HUB_TOKEN` diretas | Panggilan alat MCP mencurigakan di `/dashboard/audit-logs` (`actor_type="mcp"`) | Cabut token segera via `DELETE /api/v1/mcp-tokens/{token_id}` atau `bulk-revoke`. |
| Loop agent tak terkendali membanjiri API | Token menerima HTTP `429` (`rate_limit_rejections_total{scope="token"}`) | Workspace lain tetap aman; cabut atau hentikan token bermasalah. |
| Kill switch lupa dimatikan setelah latihan | Semua MCP agent melaporkan galat autentikasi | Kembalikan `MCP_ENABLED=true`, restart backend, lalu uji lewat `get_overview_kpi`. |

## Catatan Keamanan, Tenant, dan Tautan Terkait {#security-and-links}

- `mcp/server.py` tidak pernah membuka koneksi PostgreSQL; larangan pintas control plane ditegakkan secara arsitektural.
- Setiap pembuatan token MCP, pencabutan, dan mutasi alat dicatat ke `audit_logs` permanen dengan `actor_type="mcp"`.
- Panduan terkait: [Hubungkan Coding Agent](/docs/connect-coding-agent), [RBAC & Bukti Audit](/docs/rbac-audit-evidence), dan [Jaminan Keamanan](/docs/security-assurance).
- Verifikasi sumber: `mcp/server.py`, `backend/app/core/auth.py`, dan `backend/app/core/rbac.py`.
