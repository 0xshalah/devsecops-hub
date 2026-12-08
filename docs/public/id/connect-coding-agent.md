---
title: Hubungkan Coding Agent (MCP)
shortTitle: Hubungkan Coding Agent
summary: Sambungkan Claude Code, Cursor, Codex, Windsurf, Cline, atau OpenCode memakai token MCP hak istimewa minimal ber-hash SHA-256.
status: implemented
owner: Tata Kelola AI & Pengalaman Developer
audience: Developer, engineer AppSec, AI coding agent
lastVerifiedCommit: 510f572
---

## Tujuan dan Audiens {#purpose}

Hubungkan Claude Code, Cursor, Codex, Windsurf, Cline, atau OpenCode ke DevSecOps Hub melalui Model Context Protocol (MCP). Server MCP (`mcp/server.py`) adalah thin wrapper ketat di atas `/api/v1/*`: server ini tidak pernah menyambung langsung ke PostgreSQL, sehingga RBAC, isolasi `workspace_id`, batas laju, dan log audit permanen selalu ditegakkan secara terpusat.

## Prasyarat {#prerequisites}

- Anggota workspace berizin membuat token terbatasi di `/dashboard/mcp-tokens` (Owner atau AppSec).
- Token Bearer terbatasi (`dsh_mcp_...`) disimpan di variabel lingkungan lokal `DEVSECOPS_HUB_TOKEN` (jangan pernah di-commit ke Git).
- Untuk transport `stdio`: Python 3.12 dengan paket `mcp` dan `httpx` terpasang.
- Pastikan tombol penghenti MCP (`MCP_ENABLED`) bernilai `true` (bawaan).

## Transport dan Klien yang Didukung {#mcp-transports}

Terbitkan token terbatasi di **Dashboard -> MCP & API Tokens**, ekspor sebagai `DEVSECOPS_HUB_TOKEN`, lalu konfigurasi coding agent dengan Streamable HTTP atau `stdio` lokal.

```bash title="Claude Code CLI (Streamable HTTP)"
export DEVSECOPS_HUB_TOKEN="dsh_mcp_replace_with_your_token"
claude mcp add --transport http devsecops-hub {{MCP_URL}} --header "Authorization: Bearer $DEVSECOPS_HUB_TOKEN"
```

```json title="Cursor / Windsurf / Cline / OpenCode (mcp.json - HTTP)"
{
  "mcpServers": {
    "devsecops-hub": {
      "url": "{{MCP_URL}}",
      "headers": {
        "Authorization": "Bearer ${DEVSECOPS_HUB_TOKEN}"
      }
    }
  }
}
```

```json title="Transport stdio lokal (mcp.json - stdio)"
{
  "mcpServers": {
    "devsecops-hub": {
      "command": "python3",
      "args": ["mcp/server.py", "--transport", "stdio"],
      "env": {
        "DEVSECOPS_HUB_API_URL": "{{ORIGIN}}",
        "DEVSECOPS_HUB_TOKEN": "${DEVSECOPS_HUB_TOKEN}"
      }
    }
  }
}
```

## 7 Alat MCP dan Cakupan Hak Istimewa Minimal {#mcp-tools-catalog}

Setiap token MCP terikat pada satu workspace, kedaluwarsa otomatis (maksimal 365 hari), dan hanya memberi cakupan yang dipilih. `mcp/server.py` menyediakan 7 MCP tools:

| Nama Alat | Cakupan Wajib | Endpoint Control Plane | Kapabilitas |
| --- | --- | --- | --- |
| `get_overview_kpi` | `mcp:read` | `GET /api/v1/metrics/overview` | Mengambil KPI postur keamanan RBVM eksekutif (MTTR, tingkat lulus Policy Gate, antrean KEV). |
| `list_findings` | `mcp:read` | `GET /api/v1/findings` | Menampilkan temuan prioritas berdasarkan skor risiko RBVM komposit (filter KEV, SLA terlewati, status). |
| `get_finding_detail` | `mcp:read` | `GET /api/v1/findings/{finding_id}` | Mengambil konteks temuan lengkap mencakup lokasi berkas, rincian CVSS/EPSS/KEV, dan saran remediasi. |
| `search_sbom_cve` | `mcp:read` | `GET /api/v1/sbom/search` | Mencari paket, PURL, atau ID CVE di seluruh SBOM microservice yang terpantau. |
| `list_scan_runs` | `mcp:read` | `GET /api/v1/scan-runs` | Menampilkan riwayat scan run CI/CD terbaru beserta keputusan policy gate fail-closed. |
| `trigger_scan_run` | `mcp:trigger` | `POST /api/v1/scan-runs/trigger` | Memicu pemindaian keamanan CI khusus scan-only untuk microservice terpantau (tidak pernah memicu deploy). |
| `propose_finding_triage` | `mcp:triage_propose` | `PATCH /api/v1/findings/{finding_id}/triage` | Mengusulkan status remediasi (`in_progress` atau `resolved` saja; `risk_accepted` dan `false_positive` diblokir). |

## Hasil yang Diharapkan {#expected-output}

Verifikasi konektivitas dari coding agent dengan memanggil `get_overview_kpi(window="30d")` dan `list_findings(status="open", kev_only=true)`. Koneksi yang sehat mengembalikan JSON yang terlingkup ke workspace token tanpa membocorkan data lintas tenant.

## Mode Kegagalan dan Pemulihan {#failure-modes}

| Galat | Penyebab | Pemulihan |
| --- | --- | --- |
| `HTTP 401` pada semua panggilan alat | Token kedaluwarsa, dicabut, atau kill switch `MCP_ENABLED=false` aktif | Periksa `/dashboard/mcp-tokens` atau hubungi Owner workspace untuk memastikan `MCP_ENABLED`. |
| `HTTP 403` saat memanggil `propose_finding_triage` | Token tidak memiliki `mcp:triage_propose` atau status berupa `risk_accepted`/`false_positive` | Terbitkan token dengan `mcp:triage_propose` khusus untuk `in_progress`/`resolved`; eskalasikan waiver ke AppSec manusia. |
| `HTTP 429 Too Many Requests` | Batas geser per token (`TOKEN_RATE_LIMIT_REQUESTS=300/60s`) terlampaui | Patuhi header `Retry-After` dan gabungkan kueri memakai `page_size`. |

## Catatan Keamanan, Tenant, dan Tautan Terkait {#security-and-links}

- **Segregation of Duties**: AI agent boleh memeriksa postur, mencari SBOM, memicu pemindaian scan-only (`DEPLOY=false`), dan mengusulkan `in_progress` atau `resolved`. Agent dilarang keras menetapkan `risk_accepted` atau `false_positive`.
- **Jejak audit**: Setiap mutasi MCP menulis `actor_type="mcp"` beserta label token ke `audit_logs`.
- Panduan terkait: [Tata Kelola AI & MCP](/docs/ai-mcp-governance), [API & SDK](/docs/api-sdk), dan [RBAC & Bukti Audit](/docs/rbac-audit-evidence).
- Verifikasi sumber: `mcp/server.py` dan `backend/app/routes/mcp_tokens.py`.
