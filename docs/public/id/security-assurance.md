---
title: Jaminan Keamanan, ASVS 5.0 & ZAP DAST
shortTitle: Jaminan Keamanan
summary: Pemetaan kontrol OWASP ASVS 5.0, model ancaman STRIDE, verifikasi keamanan CI otomatis, dan baseline DAST OWASP ZAP.
status: implemented
owner: Tim Keamanan Aplikasi
audience: Asesor keamanan, auditor, engineer AppSec
lastVerifiedCommit: 877996c
---

## Tujuan dan Audiens {#purpose}

Halaman ini merangkum cara DevSecOps Hub memverifikasi postur keamanannya sendiri di CI dan staging: pemetaan formal OWASP ASVS 5.0 (`docs/security/asvs-5-mapping.md`), pemodelan ancaman STRIDE (`docs/security/threat-model.md`), rangkaian uji regresi pytest otomatis, pemindaian SAST/SCA/kontainer, serta DAST baseline pasif OWASP ZAP.

## Prasyarat {#prerequisites}

- Lingkungan Python backend lokal (`pytest`) untuk menjalankan pengujian ASVS dan pemetaan dokumentasi.
- Docker Engine dan stack staging lokal (`compose.staging.yml`) yang aktif untuk menjalankan ulang pemindaian baseline OWASP ZAP.

## Verifikasi Kontrol ASVS 5.0 dan Baseline ZAP {#assurance-controls}

CI menjalankan `backend/tests/test_security_docs_mapping.py` pada setiap build untuk memastikan setiap path berkas dan fungsi pytest yang dirujuk di `docs/security/asvs-5-mapping.md` masih ada dan lulus.

| Lapisan Jaminan | Alat / Rangkaian Uji | Cakupan Terverifikasi |
| --- | --- | --- |
| OWASP ASVS 5.0 (V2–V14) | `backend/tests/test_security_asvs.py` + rangkaian domain (`302 passed`) | Auth Argon2, MFA/step-up, SCIM, RBAC/ABAC, anti-BOLA `404`, AES-256-GCM AAD, pinning DNS SSRF, anti-replay HMAC |
| Pemindaian Rahasia | `node scripts/secret_scan.mjs` | Gate CI fail-closed yang memblokir kredensial tertanam dan kunci privat |
| SAST & Pemindaian Kontainer | Semgrep (`--config auto --error`) + Trivy `0.58.1` (`CRITICAL,HIGH --ignore-unfixed`) | Tahap Jenkins fail-closed yang mengarsipkan `semgrep.sarif`, `trivy.sarif`, `trivy-sbom.json` |
| DAST Baseline | `ghcr.io/zaproxy/zaproxy:stable` (`zap-baseline.py`, ZAP `2.17.1`) | Pemindaian pasif ke staging langsung (`http://host.docker.internal:3010`): **0 High, 2 Medium, 7 Low, 5 Informational** |

```bash title="Jalankan uji regresi ASVS dan baseline OWASP ZAP terhadap staging lokal"
cd backend && python -m pytest tests/test_security_asvs.py tests/test_security_docs_mapping.py tests/test_tenant_isolation.py -q

docker run --rm --add-host=host.docker.internal:host-gateway \
  -v "$PWD/zap-out:/zap/wrk:rw" \
  ghcr.io/zaproxy/zaproxy:stable \
  zap-baseline.py -t http://host.docker.internal:3010 -r zap-baseline.html -J zap-baseline.json
```

## Hasil yang Diharapkan {#expected-output}

- Pytest melaporkan `0 failed` pada seluruh pengujian ASVS, isolasi tenant, dan pemetaan dokumentasi.
- Baseline ZAP selesai tanpa temuan risiko High (`0 High`), menghasilkan berkas `zap-baseline.html` dan `zap-baseline.json` untuk ditinjau.

## Mode Kegagalan dan Pemulihan {#failure-modes}

| Kegagalan | Penyebab | Pemulihan |
| --- | --- | --- |
| `test_security_docs_mapping.py` gagal | Berkas keamanan atau fungsi uji yang dirujuk di `asvs-5-mapping.md` diubah namanya atau dihapus | Perbarui implementasi/tes dan `docs/security/asvs-5-mapping.md` dalam PR yang sama. |
| Tahap Semgrep atau Trivy di Jenkins keluar `1` | Temuan SAST pemblokir baru atau CVE kontainer HIGH/CRITICAL yang memiliki patch | Perbaiki temuan atau perbarui paket dasar; jangan bungkam gate tanpa tinjauan AppSec. |
| ZAP tidak dapat menjangkau `host.docker.internal:3010` | Stack staging mati atau firewall memblokir bridge kontainer | Jalankan `compose.staging.yml` dan pastikan `curl -fsS http://127.0.0.1:3010/status` berhasil. |

## Catatan Keamanan, Tenant, dan Tautan Terkait {#security-and-links}

- **Batasan jujur**: Bukti DAST saat ini adalah pemindaian baseline pasif tanpa autentikasi pada staging lokal; DAST aktif terautentikasi dan pentest pihak ketiga tidak diklaim.
- Panduan terkait: [Arsitektur](/docs/architecture), [Pipeline Capstone](/docs/capstone-pipeline), dan [RBAC & Bukti Audit](/docs/rbac-audit-evidence).
- Verifikasi sumber: `docs/security/asvs-5-mapping.md` dan `docs/security/threat-model.md`.
