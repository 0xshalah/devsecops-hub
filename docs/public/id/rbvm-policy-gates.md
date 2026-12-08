---
title: Skor Risiko RBVM & Policy Gates
shortTitle: RBVM & Policy Gates
summary: Prioritaskan risiko eksploitasi nyata lewat CVSS, FIRST EPSS, CISA KEV, dan paparan layanan dengan perhitungan MTTR yang jujur.
status: implemented
owner: Tim Rekayasa AppSec
audience: Engineer AppSec, manajer engineering, developer
lastVerifiedCommit: 510f572
---

## Tujuan dan Audiens {#purpose}

Risk-Based Vulnerability Management (RBVM) memastikan tim engineering memperbaiki kerentanan yang aktif dieksploitasi dan terpapar internet lebih dahulu, alih-alih sekadar mengejar skor CVSS teoretis. Engineer AppSec mengatur ambang batas workspace di `/dashboard/policy-gates`, sedangkan developer menindaklanjuti antrean prioritas di `/dashboard/findings`.

## Prasyarat {#prerequisites}

- Minimal satu layanan terpantau dengan tingkat paparan akurat (`internet_facing`, `internal_prod`, atau `staging_dev`) di `/dashboard/services`.
- Sinkronisasi intelijen ancaman (`POST /api/v1/threat-intel/sync`) atau ingesti SARIF dengan ID CVE agar pengayaan FIRST EPSS dan CISA KEV berjalan.

## Formula Risiko Komposit dan Pita Kebijakan {#rbvm-formula}

Setiap temuan memperoleh skor risiko komposit ternormalisasi `0-100` dari empat bobot: tingkat keparahan dasar (`CVSS`), probabilitas eksploitasi (`FIRST EPSS`), status eksploitasi aktif (`CISA KEV`), dan `Service.exposure`.

| Pita Prioritas | Target SLA Bawaan | Perilaku Gate (Fail-Closed) |
| --- | --- | --- |
| `CISA KEV` (Eksploitasi Aktif) | `3-7 hari` (override) | Langsung memblokir rilis kecuali ada risk acceptance resmi dari AppSec/Owner |
| `P0_CRITICAL` | `7 hari` | Memblokir rilis ketika jumlah melampaui ambang workspace |
| `P1_HIGH` | `14-30 hari` | Memblokir saat EPSS tinggi (`>= 0.70`) atau kebocoran rahasia terverifikasi |
| `P2_MEDIUM` | `30-90 hari` | Dipantau dengan kurva burn-down SLA dan metrik backlog mingguan |
| `P3_LOW` | `90-180 hari` | Dicatat tanpa memblokir pipeline CI |

Ambil daftar temuan KEV terbuka atau periksa policy gate aktif melalui API:

```bash title="Ambil temuan KEV prioritas dan policy gate aktif"
curl -fsS -H "Authorization: Bearer $DEVSECOPS_HUB_TOKEN" \
  "{{ORIGIN}}/api/v1/findings?status=open&kev_only=true&page=1&page_size=20"

curl -fsS -H "Authorization: Bearer $DEVSECOPS_HUB_TOKEN" \
  "{{ORIGIN}}/api/v1/policies"
```

## Perhitungan MTTR yang Jujur {#honest-mttr}

Pemindaian CI berulang memperbarui `last_seen_at` tanpa pernah mereset `first_seen_at`. Temuan berstatus `false_positive` atau `risk_accepted` dikecualikan dari perhitungan MTTR agar metrik kecepatan remediasi tidak dapat dimanipulasi.

## Hasil yang Diharapkan {#expected-output}

`GET /api/v1/metrics/overview?window=30d` mengembalikan `mttr_hours`, `policy_gate_pass_rate`, `kev_open_count`, `sla_overdue_count`, serta deret harian burn-down kerentanan yang dihitung langsung di SQL.

## Mode Kegagalan dan Pemulihan {#failure-modes}

| Gejala | Penyebab | Pemulihan |
| --- | --- | --- |
| Jumlah KEV menampilkan `0` padahal ada CVE terkenal | Cache intelijen ancaman belum disegarkan | Panggil `POST /api/v1/threat-intel/sync` (memerlukan izin `intel:sync`). |
| Gate menghasilkan `FAIL` untuk false positive yang terverifikasi | Temuan masih berstatus `open` | Minta AppSec atau Owner manusia menetapkan `false_positive` disertai alasan wajib lewat `PATCH /api/v1/findings/{id}/triage`. |
| Jumlah pelanggaran SLA melampaui perkiraan | Paparan layanan salah diklasifikasi sebagai `internet_facing` | Perbarui tingkat paparan melalui `PATCH /api/v1/services/{id}`. |

## Catatan Keamanan, Tenant, dan Tautan Terkait {#security-and-links}

- Setiap perubahan triase menulis catatan permanen ke `audit_logs` yang merekam `actor_type`, `actor_id`, `reason`, dan `expires_at` opsional untuk penerimaan risiko sementara.
- Panduan terkait: [Policy Gate CI/CD](/docs/ci-policy-gate), [RBAC & Bukti Audit](/docs/rbac-audit-evidence), dan [Kinerja & Kuota](/docs/performance).
- Verifikasi sumber: `backend/app/routes/findings.py` dan `backend/app/routes/metrics.py`.
