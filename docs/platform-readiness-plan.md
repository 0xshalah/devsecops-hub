# Platform readiness plan: 12 sektor di luar fleksibilitas UI

Status: rencana eksekusi, 2026-12-03. Baseline kode: `3a2ffdc`.
Dokumen ini melengkapi, bukan mengganti:

- `docs/flexibility-plan.md` dan `docs/flexibility-gap-audit.md` untuk fleksibilitas daftar.
- `docs/practicality-plan.md` untuk preset, probe, saved view, config transfer, dan P3 automation.
- `docs/soft-delete.md` untuk siklus arsip, Trash, dan restore.

## 1. Mengapa sektor ini belum masuk peta lama

Peta lama menjawab pertanyaan: "apakah operator bisa memakai halaman ini?".
Peta ini menjawab pertanyaan yang lebih besar: "apakah platform ini bisa dipercaya,
dioperasikan, dipulihkan, diskalakan, dan dijual?".

Skor 1-10 di sini adalah **operational readiness**, bukan jumlah tombol:

| Nilai | Arti |
|---:|---|
| 1-2 | Hanya berjalan di laptop pengembang; tidak ada bukti, alert, atau prosedur pulih. |
| 3-4 | Ada komponen dasar, tetapi kegagalan masih manual dan tidak terukur. |
| 5-6 | Bisa dipakai tim kecil; batas skala, audit, dan pemulihan belum terbukti. |
| 7-8 | Ada guardrail, observability, test, dan runbook; perlu hardening. |
| 9-10 | Self-service, fail-safe, terukur, bisa dipulihkan, dan punya bukti uji berkala. |

Skor awal:

| # | Sektor | Skor | Risiko utama |
|---|---|---:|---|
| 1 | Observability & incident response | 2 | Otomasi dan ingestion gagal tanpa terlihat |
| 2 | Backup, DR, migration safety | 2 | Kehilangan data atau migrasi tidak bisa dibatalkan |
| 3 | Performance & scalability | 4 | Tenant besar membuat UI/API time-out |
| 4 | Enterprise identity & access | 5 | Belum layak untuk organisasi dengan SSO/MFA/SCIM |
| 5 | Data governance & privacy | 3 | DSAR, legal hold, dan retensi per objek belum ada |
| 6 | Integration lifecycle | 6 | Baru Jenkins yang matang; webhook retry/rotasi belum |
| 7 | Release engineering | 4 | CI ada, deploy/rollback/promotion belum |
| 8 | Security assurance & compliance | 5 | Test keamanan ada, bukti eksternal dan threat model belum |
| 9 | Accessibility, mobile, i18n | 3 | Belum ada WCAG, keyboard, atau uji mobile |
| 10 | API platform & developer experience | 5 | Kontrak API belum stabil untuk pihak ketiga |
| 11 | AI/MCP governance | 5 | Scope token ada, approval dan evaluasi agent belum |
| 12 | Commercial controls | 1 | Belum ada plan, quota, metering, atau billing |

## 2. Aturan eksekusi

Setiap batch harus memenuhi definisi selesai yang sama:

1. Backend, migrasi, UI, permission, i18n, dan test masuk dalam satu batch.
2. Migrasi idempoten (`IF NOT EXISTS`, default kolom) dan diuji pada Postgres nyata.
3. Cross-tenant selalu 404; permission baru memakai `require_permission` yang lebih ketat.
4. Setiap job async punya retry, timeout, dead-letter, dan metrik.
5. Setiap aksi destruktif punya approval opsional dan audit yang bisa dibaca.
6. Tidak ada secret di response, log, audit metadata, atau config export.
7. Bukti wajib: `pytest`, `tsc --noEmit`, `bun run lint`, `i18n-audit`, `bun run build`, dan CI hijau pada SHA yang di-push.
8. Batch yang mengubah UI dismoke di browser dengan sesi nyata, bukan hanya build.
9. Setiap batch menambah satu runbook atau memperbarui runbook yang ada.
10. Batch yang gagal acceptance tidak boleh ditandai selesai.

## 3. Urutan gelombang

| Gelombang | Sektor | Gerbang keputusan |
|---|---|---|
| **Wave 1** | 1, 2 | Jangan aktifkan automation produksi sebelum alert dan restore terbukti. |
| **Wave 2** | 3, 4, 5 | Jangan onboarding tenant besar sebelum load test dan isolasi data terbukti. |
| **Wave 3** | 6, 7, 8 | Jangan rilis publik sebelum rollback, security gate, dan pen test review. |
| **Wave 4** | 9, 10, 11, 12 | Bisa berjalan paralel setelah kontrak API dan identitas stabil. |

Estimasi kasar dengan 1 full-stack engineer + 1 infra/security reviewer:

| Gelombang | Estimasi |
|---|---:|
| Wave 1 | 3 minggu |
| Wave 2 | 6 minggu |
| Wave 3 | 6 minggu |
| Wave 4 | 6-8 minggu |
| **Total** | **21-23 minggu** |

Kalau hanya 1 engineer tanpa reviewer, kalikan sekitar 1,5-2x. Ini bukan janji tanggal;
ini urutan agar risiko data loss dan outage dikurangi lebih dulu.

---

## 4. Sektor 1: Observability & incident response

**Skor awal: 2/10.**

Yang sudah ada: `/health`, `/api/v1/health/live`, `/api/v1/health/ready`, request ID di log,
`Server-Timing` middleware, dan health loop Jenkins. Yang belum: metrik, trace, dashboard,
alert, SLO, runbook, status page, dan game day.

### Definisi 10/10

1. Log terstruktur memuat `request_id`, `workspace_id`, `actor_type`, route, status, dan durasi;
   tidak ada token, cookie, SARIF body, atau PII.
2. `/metrics` Prometheus menyediakan RED metrics per route, DB pool, ingestion, cron, automasi,
   connector health, notifikasi, dan storage.
3. Trace end-to-end untuk API -> DB -> connector, dengan sampling yang bisa diatur.
4. Dashboard untuk API, ingestion, automation, notifikasi, dan connector.
5. Alert rule dengan severity, runbook link, dan deduplikasi.
6. SLO + error budget untuk API, ingestion, dan automation.
7. Incident severity, role, komunikasi, dan postmortem template.
8. Status page dan maintenance mode.
9. Synthetic check untuk login, health, ingest, dan cron.
10. Game day bulanan: matikan DB, connector, cron, dan notification channel.

### Batch

| Batch | Isi | Acceptance |
|---|---|---|
| O1 | Log contract + `/metrics` + route histogram + DB pool gauge | Test unit untuk label; scrape menghasilkan series; tidak ada secret |
| O2 | Trace API/DB/connector + dashboard dasar | Satu request menghasilkan trace lengkap; dashboard menampilkan p95 dan error rate |
| O3 | Alert rules + SLO + runbook | Inject 500 dan cron gagal memicu alert; runbook bisa diikuti |
| O4 | Status page + maintenance mode + game day | Maintenance mode menolak mutation dengan pesan jelas; game day menghasilkan postmortem |

**Bukti wajib:** satu dashboard screenshot/URL, satu alert yang benar-benar fired, satu trace ID,
dan satu runbook yang diuji. **Estimasi: 2 minggu.**

---

## 5. Sektor 2: Backup, DR, migration safety

**Skor awal: 2/10.**

Migrasi saat ini forward-only di `migrations/*.sql`. Tidak ada backup terjadwal, uji restore,
RPO/RTO, PITR, atau rollback migrasi di repo. Deployment runbook menjelaskan deploy, bukan
pemulihan.

### Definisi 10/10

1. RPO/RTO tertulis per komponen: Postgres, storage SARIF/SBOM, konfigurasi.
2. Backup terenkripsi terjadwal + retensi + monitoring kegagalan.
3. PITR atau snapshot harian yang bisa direstore ke waktu tertentu.
4. Restore drill berkala, termasuk restore tenant tunggal.
5. Migrasi memakai pola expand/contract; ada dry-run dan checksum.
6. Rollback aplikasi dan migrasi diuji, bukan hanya teori.
7. Backup tidak menyertakan secret mentah; secret dipulihkan dari secret manager.
8. Restore mempertahankan audit log, soft delete, dan relasi workspace.
9. Ada prosedur karantina data rusak tanpa menghentikan tenant lain.
10. Ada bukti tanggal restore terakhir dan hasil verifikasinya.

### Batch

| Batch | Isi | Acceptance |
|---|---|---|
| D1 | Backup policy + script + monitoring | Backup harian jalan; kegagalan memicu alert; enkripsi diverifikasi |
| D2 | Restore drill + tenant-scoped restore | Restore ke DB bersih; hitung baris dan audit cocok; tenant lain tidak bocor |
| D3 | Migration safety + dry-run + checksum | Migrasi baru lolos dry-run di salinan; ada rencana rollback per migrasi |
| D4 | DR runbook + game day | Simulasi kehilangan DB dan storage; RTO terukur |

**Bukti wajib:** log restore, daftar baris sebelum/sesudah, dan waktu restore.
**Estimasi: 1,5-2 minggu.**

---

## 6. Sektor 3: Performance & scalability

**Skor awal: 4/10.**

Paging server, beberapa index, dan batas ekspor sudah ada. Belum ada load test, baseline p95,
uji dataset besar, audit query plan, job queue, backpressure, atau rate limit per tenant.

### Definisi 10/10

1. Profil beban: 1 tenant kecil, 1 tenant besar (100 service, 100k finding), dan burst ingest.
2. Budget p95 per endpoint dan per halaman; regresi >20% menggagalkan CI.
3. Dataset seed yang deterministik dan bisa diulang.
4. Audit query plan untuk findings, scan runs, audit logs, metrics, SBOM.
5. Tidak ada N+1 pada endpoint daftar; test query count.
6. Job berat (evidence, archive, digest, retest) berjalan di queue/worker, bukan request.
7. Backpressure dan timeout pada connector, storage, dan webhook.
8. Rate limit per token/tenant untuk ingest dan API publik.
9. Kapasitas ditulis: koneksi DB, storage, worker, dan biaya per 1k finding.
10. Dashboard performa dan alert untuk p95, queue depth, dan error rate.

### Batch

| Batch | Isi | Acceptance |
|---|---|---|
| P1 | Load harness + seed 100k finding | Satu perintah menghasilkan laporan p50/p95/p99 |
| P2 | Query/index audit + N+1 guard | Semua endpoint daftar < budget; test query count lulus |
| P3 | Queue/worker untuk job berat | Request tidak menunggu PDF/archive; retry dan dead-letter terlihat |
| P4 | Rate limit + kapasitas + biaya | Uji burst tidak menjatuhkan health; dokumen kapasitas tersedia |

**Bukti wajib:** laporan load test sebelum/sesudah, query plan, dan grafik queue depth.
**Estimasi: 2-3 minggu.**

---

## 7. Sektor 4: Enterprise identity & access

**Skor awal: 5/10.**

Sudah ada SSO GitHub/OIDC, cookie HttpOnly, 4 role tetap, invite member, dan session revocation.
Belum ada MFA/TOTP, SCIM, custom role, break-glass, service account, atau kebijakan SSO per
workspace. Gap MFA sudah tercatat di `docs/flexibility-gap-audit.md`.

### Definisi 10/10

1. SSO per workspace bisa diwajibkan; password lokal bisa dimatikan.
2. MFA/TOTP dan recovery code; step-up untuk aksi berisiko.
3. SCIM 2.0 untuk provision/deprovision user dan group.
4. Role tetap + custom role/ABAC dengan permission eksplisit.
5. Service account untuk CI/MCP dengan scope, expiry, dan rotasi.
6. Break-glass owner dengan approval dan audit.
7. Session/device list, revoke satu/semua, dan idle timeout.
8. Token lifecycle: prefix, hash, last used, revoke, rotate, expiry.
9. Audit semua perubahan role, SSO, MFA, dan token.
10. Cross-tenant 404 dan test matriks role untuk setiap endpoint baru.

### Batch

| Batch | Isi | Acceptance |
|---|---|---|
| I1 | Custom role + permission matrix | Role baru tidak bisa melebihi owner; test 403/404 |
| I2 | MFA/TOTP + recovery + step-up | Login MFA; step-up untuk purge/role change |
| I3 | SCIM + SSO enforcement | Deprovision via SCIM mencabut sesi; workspace bisa memaksa SSO |
| I4 | Service account + break-glass + device | Token scope/expiry; break-glass butuh approval dan tercatat |

**Bukti wajib:** matriks role, test SCIM, dan audit perubahan role.
**Estimasi: 3-4 minggu.**

---

## 8. Sektor 5: Data governance & privacy

**Skor awal: 3/10.**

Soft delete/Trash, retensi SARIF, dan audit log sudah ada. Belum ada data map, klasifikasi PII,
legal hold, DSAR, retensi per objek, residency, atau daftar subprocessor.

### Definisi 10/10

1. Data inventory per tabel: owner, klasifikasi, retensi, dan dasar hukum.
2. Retensi per objek: finding, scan run, SBOM, evidence, audit, notification.
3. Legal hold yang mengalahkan retensi dan purge.
4. DSAR: export semua data user/tenant dan delete dengan bukti.
5. PII redaction pada log, evidence, dan notifikasi.
6. Data residency/pilihan region jika SaaS.
7. Daftar subprocessor dan jalur transfer data.
8. Audit akses data sensitif dan download evidence.
9. Purge verification: jumlah, hash, dan sertifikat penghapusan.
10. Test yang membuktikan tenant lain tidak bisa export/delete.

### Batch

| Batch | Isi | Acceptance |
|---|---|---|
| G1 | Data inventory + klasifikasi + retensi | Tabel data map disetujui; setiap tabel punya retensi |
| G2 | Legal hold + purge guard | Hold memblokir purge; release hold tercatat |
| G3 | DSAR export/delete | Export lengkap dan delete terverifikasi per tenant |
| G4 | Redaction + residency + subprocessor | Log/evidence tidak memuat PII; dokumen subprocessor tersedia |

**Bukti wajib:** data map, DSAR dry-run, dan sertifikat purge.
**Estimasi: 2-3 minggu.**

---

## 9. Sektor 6: Integration lifecycle

**Skor awal: 6/10.**

Jenkins sudah punya preset, probe, job discovery, routing, failover, dan riwayat trigger.
Belum ada parity GitHub/GitLab, OAuth app install, webhook retry/dead-letter, rotasi secret
dengan konfirmasi, atau SLO kesehatan konektor.

### Definisi 10/10

1. Provider matrix: Jenkins, GitHub Actions, GitLab CI, webhook generik.
2. OAuth/GitHub App install flow, bukan hanya token manual.
3. Webhook delivery store: attempt, response, retry, dead-letter, replay.
4. Secret rotation dengan grace period dan audit.
5. Connector health SLO + alert + riwayat error tersanitasi.
6. Versioning kontrak provider dan adapter.
7. Sandbox connector untuk uji tanpa menyentuh produksi.
8. Rate limit dan backoff per provider.
9. Mapping error provider ke error domain yang konsisten.
10. Test kontrak untuk setiap provider, bukan hanya Jenkins.

### Batch

| Batch | Isi | Acceptance |
|---|---|---|
| N1 | Provider abstraction + GitHub/GitLab | Dua provider lulus kontrak trigger/ingest |
| N2 | Webhook delivery store + retry/DLQ | Gagal 3x masuk DLQ; replay berhasil |
| N3 | Secret rotation + grace period | Rotasi tanpa downtime; secret lama dicabut |
| N4 | Health SLO + sandbox + rate limit | Dashboard health; sandbox tidak mengirim build nyata |

**Bukti wajib:** delivery log, replay, dan test kontrak provider.
**Estimasi: 2-3 minggu.**

---

## 10. Sektor 7: Release engineering

**Skor awal: 4/10.**

Jenkins menjalankan test, lint, build, i18n, SCA, dan optional SARIF gate. Tidak ada deploy
stage, rollback, canary, feature flag, environment promotion, atau migration dry-run.

### Definisi 10/10

1. Artefak immutable: image digest, SBOM, signature, provenance.
2. Pipeline: test -> build -> scan -> sign -> deploy staging -> smoke -> promote.
3. Migrasi dijalankan sebagai gate dengan dry-run dan backup.
4. Rollback aplikasi satu perintah; rollback migrasi terdokumentasi.
5. Feature flag untuk fitur berisiko.
6. Canary/blue-green untuk backend dan frontend.
7. Environment config terpisah dan tervalidasi.
8. Changelog dan release note otomatis.
9. Deployment audit: siapa, kapan, SHA, dan hasil smoke.
10. Latihan rollback berkala.

### Batch

| Batch | Isi | Acceptance |
|---|---|---|
| R1 | Build artifact + SBOM + signature | Image punya digest, SBOM, dan signature |
| R2 | Migration gate + smoke test | Migrasi gagal menghentikan deploy; smoke test wajib |
| R3 | Deploy staging + promote + rollback | Rollback < 10 menit; audit deploy tercatat |
| R4 | Feature flag + canary | Flag bisa mematikan fitur; canary 10% lalu 100% |

**Bukti wajib:** log deploy, digest image, dan rollback yang diuji.
**Estimasi: 2-3 minggu.**

---

## 11. Sektor 8: Security assurance & compliance

**Skor awal: 5/10.**

Sudah ada test ASVS, SSRF guard, AES-GCM, HMAC webhook, RBAC matrix, dan pip-audit.
Belum ada threat model formal, pen test eksternal, DAST, secret scanning, dependency gate yang
memblokir, SBOM aplikasi sendiri, atau mapping kontrol compliance.

### Definisi 10/10

1. Threat model per alur: auth, ingest, connector, storage, MCP, automation.
2. ASVS 5.0 mapping dengan bukti test per kontrol.
3. SAST, SCA, secret scanning, dan container scanning berjalan sebagai gate.
4. DAST untuk route publik dan auth.
5. Pen test eksternal dan remediasi tervalidasi.
6. IR plan: severity, containment, notification, forensics.
7. Vulnerability disclosure policy dan SLA.
8. SBOM aplikasi dan dependency policy.
9. Mapping SOC2/ISO 27001 atau set kontrol yang dipilih.
10. Evidence pack yang bisa diberikan ke auditor.

### Batch

| Batch | Isi | Acceptance |
|---|---|---|
| S1 | Threat model + ASVS mapping | Setiap alur punya mitigasi dan test |
| S2 | CI security gates | Critical vuln memblokir merge; secret scan wajib |
| S3 | DAST + pen test + remediation | Temuan tinggi ditutup atau diterima owner |
| S4 | IR + disclosure + compliance evidence | Tabletop IR; evidence pack lengkap |

**Bukti wajib:** threat model, laporan pen test, dan evidence pack.
**Estimasi: 3-4 minggu** (pen test external bisa lebih lama).

---

## 12. Sektor 9: Accessibility, mobile, i18n quality

**Skor awal: 3/10.**

i18n audit saat ini hanya memeriksa paritas key. Belum ada axe/WCAG, uji keyboard, screen reader,
layout 360px, RTL, atau uji error/loading state.

### Definisi 10/10

1. WCAG 2.2 AA untuk halaman utama; axe otomatis di CI.
2. Keyboard-only: fokus terlihat, urutan logis, tidak ada trap.
3. Screen reader: label, role, live region, error announcement.
4. Kontras warna dan target sentuh memenuhi AA.
5. Layout 360/768/1280 tanpa horizontal scroll.
6. RTL berfungsi untuk semua komponen inti.
7. Empty, loading, error, dan unauthorized state punya desain dan test.
8. i18n bukan hanya key, tetapi kualitas terjemahan dan panjang teks.
9. Tidak ada teks hardcoded di JSX.
10. Audit a11y manual per rilis.

### Batch

| Batch | Isi | Acceptance |
|---|---|---|
| U1 | axe + audit WCAG | 0 critical/serious di halaman utama |
| U2 | Keyboard + focus + screen reader | Semua alur bisa diselesaikan tanpa mouse |
| U3 | Responsive + RTL | 360px dan RTL lulus screenshot test |
| U4 | Error/loading/i18n quality | Semua state punya test dan copy Indonesia |

**Bukti wajib:** laporan axe, rekaman keyboard, dan screenshot 360px.
**Estimasi: 2 minggu.**

---

## 13. Sektor 10: API platform & developer experience

**Skor awal: 5/10.**

FastAPI menghasilkan OpenAPI, BFF proxy ada, dan `/api/v1` sudah dipakai. Belum ada kebijakan
versi/deprecation, error envelope seragam, idempotency key, SDK, sandbox, atau dokumentasi webhook.

### Definisi 10/10

1. Kontrak versi: kompatibilitas, deprecation window, changelog.
2. Error envelope seragam: code, message, request_id, details.
3. Pagination cursor/offset konsisten dan didokumentasikan.
4. Idempotency key untuk mutation berisiko.
5. Rate limit dan quota per token.
6. OpenAPI dengan contoh request/response dan schema error.
7. SDK TypeScript/Python minimal.
8. Sandbox token dan data uji.
9. Dokumentasi webhook: signature, retry, replay, event types.
10. Contract test yang mencegah breaking change.

### Batch

| Batch | Isi | Acceptance |
|---|---|---|
| A1 | Error envelope + pagination + idempotency | Semua endpoint baru konsisten; contract test lulus |
| A2 | OpenAPI examples + SDK | SDK bisa memanggil health, findings, ingest |
| A3 | Sandbox + rate limit | Token sandbox tidak menyentuh data produksi |
| A4 | Webhook docs + changelog | Dokumentasi lengkap dan diuji |

**Bukti wajib:** OpenAPI, SDK contoh, dan contract test.
**Estimasi: 2-3 minggu.**

---

## 14. Sektor 11: AI/MCP governance

**Skor awal: 5/10.**

MCP token punya scope `mcp:read`, `mcp:trigger`, `mcp:triage_propose`, dan audit. Belum ada
approval manusia untuk aksi agent, uji prompt injection, batas eksfiltrasi data, evaluasi agent,
atau kuota biaya per token.

### Definisi 10/10

1. Scope minimum dan deny-by-default untuk semua tool MCP.
2. Aksi berisiko (triage, archive, trigger) butuh approval manusia atau policy.
3. Prompt injection dan data exfiltration test.
4. Batas data yang boleh dibaca agent; redaction PII.
5. Audit lengkap: token, agent, tool, argumen tersanitasi, hasil.
6. Eval suite untuk kualitas dan keamanan agent.
7. Rate limit, kuota biaya, dan kill switch.
8. Tidak ada jalur agent ke deploy produksi.
9. Dokumentasi tool dan contoh aman.
10. Review berkala akses token.

### Batch

| Batch | Isi | Acceptance |
|---|---|---|
| M1 | Scope + policy engine | Tool di luar scope 403; policy teruji |
| M2 | Approval + kill switch | Aksi berisiko menunggu approval; kill switch memutus akses |
| M3 | Red-team + eval | Prompt injection tidak membocorkan data |
| M4 | Audit + cost + docs | Biaya per token terlihat; dokumentasi lengkap |

**Bukti wajib:** hasil eval, audit tool call, dan kill switch yang diuji.
**Estimasi: 2-3 minggu.**

---

## 15. Sektor 12: Commercial controls

**Skor awal: 1/10.**

Model `Workspace` belum punya plan/quota; tidak ada usage metering, billing, trial, atau
entitlement. Ini bisa ditunda kalau produk tetap self-hosted, tetapi tidak bisa disebut
"SaaS-ready" tanpa ini.

### Definisi 10/10

1. Plan dan entitlement: seat, service, scan, storage, retention.
2. Usage metering yang akurat dan bisa diaudit.
3. Billing provider (Stripe atau lain) dengan webhook idempoten.
4. Trial, grace period, dunning, dan pembatasan saat gagal bayar.
5. Quota enforcement di API, bukan hanya UI.
6. Usage dashboard untuk admin.
7. Proration, upgrade/downgrade, dan invoice.
8. Pajak/currency jika diperlukan.
9. Audit perubahan plan dan kuota.
10. Test bahwa tenant melewati kuota tidak merusak tenant lain.

### Batch

| Batch | Isi | Acceptance |
|---|---|---|
| C1 | Plan + entitlement model | Workspace punya plan; limit terbaca di API |
| C2 | Usage metering | Angka usage cocok dengan event; bisa diekspor |
| C3 | Billing + webhook | Webhook idempoten; gagal bayar membatasi fitur |
| C4 | Quota enforcement + dashboard | Uji over-quota; tenant lain tidak terpengaruh |

**Bukti wajib:** invoice uji, usage report, dan test over-quota.
**Estimasi: 3-4 minggu.**

---

## 16. Dependency graph

```text
OBS ──> INT ──> REL
 │       │       │
 ├──> SEC        │
 │               │
DR ──────────────┘

PERF ──> DATA ──> COM
  │        │
IAM ───────┘
  │
  ├──> AI
  └──> API

UX ── independen, tetapi butuh API stabil untuk test end-to-end
```

Aturan:

- OBS dan DR harus lebih dulu; tanpa itu batch lain tidak bisa dibuktikan gagal/pulih.
- IAM sebelum DATA dan AI, karena DSAR dan approval butuh identitas yang kuat.
- PERF sebelum COM, karena quota butuh metering yang akurat.
- REL setelah DR; rollback tanpa backup bukan rollback.
- API dan UX bisa paralel setelah kontrak error/pagination stabil.

## 17. Definition of done per gelombang

### Wave 1
- [ ] Dashboard API, ingestion, automation, dan connector hidup.
- [ ] Alert 500, cron gagal, dan DB down benar-benar fired.
- [ ] Restore Postgres + storage ke lingkungan bersih berhasil.
- [ ] Migrasi baru punya dry-run dan rollback plan.
- [ ] Runbook insiden dan restore bisa diikuti orang lain.

### Wave 2
- [ ] Load test 100k finding lulus budget p95.
- [ ] Tidak ada N+1 pada endpoint daftar.
- [ ] Custom role, MFA, SCIM, service account, break-glass teruji.
- [ ] Data map, legal hold, DSAR, purge proof tersedia.
- [ ] Tenant besar tidak mengganggu tenant kecil.

### Wave 3
- [ ] Dua provider CI lulus contract test.
- [ ] Webhook retry/DLQ/replay terbukti.
- [ ] Deploy staging, promote, rollback < 10 menit.
- [ ] Critical vuln memblokir merge.
- [ ] Pen test tinggi ditutup atau diterima owner.
- [ ] Threat model dan evidence pack tersedia.

### Wave 4
- [ ] WCAG 2.2 AA halaman utama lulus axe + keyboard.
- [ ] OpenAPI + SDK + sandbox berjalan.
- [ ] Agent tidak bisa keluar scope; approval dan kill switch teruji.
- [ ] Plan/quota/metering/billing terbukti dengan invoice uji.

## 18. Yang tidak dilakukan di plan ini

- Tidak menulis kode pada mode ini.
- Tidak mengubah migration, API, UI, atau CI.
- Tidak mengklaim skor baru sampai ada test dan bukti.
- Tidak menjanjikan tanggal; estimasi bisa berubah setelah spike O1/D1/P1.

## 19. Langkah berikutnya

1. Setujui urutan Wave 1.
2. Saya buat plan eksekusi detail O1-D1 (file, endpoint, migration, test, acceptance) seperti
   `docs/practicality-plan.md`.
3. Setelah O1-D1 hijau, baru masuk O2-D2 dan seterusnya.

## 20. Execution status (2026-12-04)

Wave 1 already has a verified core:

- O1: partial. `/metrics`, request/DB/cron/connector series, `/api/v1/status`, maintenance mode,
  alert rules, dashboard, and runbook are shipped. Prometheus/Alertmanager were run only for a
  temporary local drill.
- O2: partial. Request metrics and pool/connector/cron signals exist; distributed tracing and
  real dashboards are not installed.
- O3: partial. Alert rules are unit-tested with promtool; `DevSecOpsHubDown` and
  `DevSecOpsHubDatabaseDown` fired in a live local Prometheus/Alertmanager drill. No persistent
  production Alertmanager deployment yet.
- O4: partial. A public `/status` page exists and was rendered in EN/ID. A scheduled game day is
  still open; the local DR drill covers logical restore only.
- D1: partial. Backup script, checksum, encryption, retention, and a real local backup pass.
- D2: partial. Restore drill passed with matching counts; tenant-scoped restore UI/procedure is
  still manual.
- D3: partial. Migration dry-run script and a rolled-back migration pass; expand/contract policy is
  documented but not enforced in CI.
- D4: partial. `scripts/dr_drill.sh` performed a real local backup/restore/count check and dropped
  the drill database. A full DR game day with a network/primary failover is still open.

Evidence: `docs/evidence/observability/2026-12-04-verification.md`.

## 21. Wave 2-4 execution status (2026-12-05)

The remaining waves are not honestly "done" in one session. This is what is now implemented and
verified, with the open items named.

### Wave 2: performance, identity, data governance

- P1 partial: `scripts/load_test.py` exists and produced `p50 13.77 ms`, `p95 38.82 ms`,
  `p99 96.44 ms` over 60 health/status/metrics requests with zero 5xx. The 100k-finding seed and
  findings-page budget are still open.
- Tenant isolation: `backend/tests/test_tenant_isolation.py` proves cross-tenant service, legal
  hold, and release lookups return 404 and lists do not leak rows.
- Legal hold: `legal_holds` table, `/api/v1/platform/legal-holds`, release endpoint, and a purge
  guard in `records_service.py`; `test_platform_controls.py` proves purge is blocked until release.
- Entitlements and usage: `workspace_entitlements` table, plan/limits/usage API, service and
  finding quota guards, and a dashboard at `/dashboard/platform`.
- Not done: MFA/TOTP, SCIM, custom roles, break-glass, device/session list, 100k seed.

### Wave 3: integration, release, security assurance

- Release runbook: `docs/runbooks/release.md`; smoke script: `scripts/smoke_test.sh`.
- Secret scan: `scripts/secret_scan.sh`; wired into Jenkins as a stage.
- Threat model and auditor evidence pack: `docs/security/threat-model.md`,
  `docs/compliance/evidence-pack.md`.
- CI already runs pytest, lint, tsc, build, i18n, SCA, and optional SARIF gate.
- Not done: webhook outbound DLQ/replay, secret rotation with grace, canary/blue-green, immutable
  image signing/provenance, external pen test, deploy stage with automatic rollback.

### Wave 4: accessibility, API platform, AI governance, commercial

- Public `/status` page (EN/ID) and `/dashboard/platform` for usage and legal holds.
- MCP kill switch: `MCP_ENABLED=false` rejects every `dsh_mcp_*` bearer before route dispatch;
  tested in `test_platform_controls.py`.
- API contract and SDK: `docs/api/versioning.md`, `sdk/python/devsecops_hub.py`,
  `sdk/typescript/index.ts`.
- Accessibility checklist: `docs/runbooks/accessibility.md`.
- Not done: axe CI, keyboard/screen-reader transcript, RTL screenshots, uniform error envelope,
  idempotency keys, sandbox tokens, agent prompt-injection eval, billing provider/webhooks,
  proration/dunning.

### Verification for this batch

```text
pytest: 234 passed
i18n: 1759 keys, 0 blocking
tsc: 0 errors
lint: 0 errors
build: success
Jenkins: build #85 SUCCESS on `c5de8be6f3ac31f435ed7758d31fd3fcfe39d0dd` (151727 ms).
```

## 22. Wave 1 close-out status (2026-12-08)

All eight Wave 1 batches (`O1`–`O4`, `D1`–`D4`) are implemented, live-verified against local `dsh-pg`,
evidenced under `docs/evidence/waves/`, and green on Jenkins (`#88`–`#95`). Backend suite increased
from `234` to `261` passing tests with `0` failures.

| # | Sector | Score before | Score after | Evidence | Jenkins CI | Remaining gaps / BLOCKED |
|---|---|---:|---:|---|---|---|
| 1 | Observability & incident response | 2/10 | 8/10 | `docs/evidence/waves/O1.md`, `O2.md`, `O3.md`, `O4.md` | `#88`–`#91` SUCCESS | Persistent production Prometheus/Alertmanager & external receiver, Grafana UI screenshot, OTLP cross-process export, second-person runbook walkthrough (BLOCKED: single operator), external synthetic probe |
| 2 | Backup, DR, migration safety | 2/10 | 8/10 | `docs/evidence/waves/D1.md`, `D2.md`, `D3.md`, `D4.md` | `#92`–`#95` SUCCESS | Continuous WAL/PITR & off-site backup storage, production `.env.prod` sidecar run, full multi-host network failover (BLOCKED: single host), live InsForge bucket (BLOCKED: no `INSFORGE_SERVICE_KEY`), self-service tenant restore UI |

## 23. Wave 2 close-out status (2026-12-08)

All twelve Wave 2 batches (`P1`–`P4`, `I1`–`I4`, `G1`–`G4`) are implemented, applied to local `dsh-pg` with verified rollbacks, evidenced under `docs/evidence/waves/`, and green on Jenkins (`#96`, `#98`–`#108`). Backend suite increased from `261` to `288` passing tests with `0` failures.

| # | Sector | Score before | Score after | Evidence | Jenkins CI | Remaining gaps / BLOCKED |
|---|---|---:|---:|---|---|---|
| 3 | Performance & scalability | 4/10 | 8/10 | `docs/evidence/waves/P1.md`, `P2.md`, `P3.md`, `P4.md` | `#96`, `#98`–`#100` SUCCESS | Distributed Redis/Postgres rate-limit backing and multi-replica worker load test (BLOCKED: single host); `aislop` CLI not installed locally (limits enforced manually + `oxlint`/`tsc`) |
| 4 | Enterprise identity & access | 5/10 | 8/10 | `docs/evidence/waves/I1.md`, `I2.md`, `I3.md`, `I4.md` | `#101`–`#104` SUCCESS | Live external Okta / Entra ID SAML/SCIM push tenant integration (BLOCKED: no paid external IdP); dedicated frontend management pages for custom roles / MFA / SCIM |
| 5 | Data governance & privacy | 3/10 | 8/10 | `docs/evidence/waves/G1.md`, `G2.md`, `G3.md`, `G4.md` | `#105`–`#108` SUCCESS | Multi-region SaaS customer region selector (BLOCKED: single Postgres cluster); live InsForge `auth.users` hard-delete webhook hook (external to local test environment) |
