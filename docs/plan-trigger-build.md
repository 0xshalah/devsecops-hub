# Peta build: tombol "Run build" yang memicu Jenkins

Tujuan: dari halaman **CI Connectors**, pengguna menekan satu tombol dan Jenkins benar-benar
menjalankan job, lalu hasil scan-nya kembali ke hub lewat pipeline yang sudah ada.

## Alur data

```
[UI] tombol "Jalankan build" (hanya provider jenkins, butuh connectors:operate)
   │  POST /api/v1/connectors/{id}/trigger  { job_name?: "devsecops-hub-ci" }
   ▼
[BFF Next.js] /api/backend/... meneruskan cookie sesi + x-workspace-id
   ▼
[FastAPI] require_permission(CONNECTORS_OPERATE)
   ├─ get_connector_or_404(workspace, id)            → 404 lintas tenant
   ├─ provider != jenkins                            → 400
   ├─ job_name: body > config_json.job_name > nama connector
   ├─ token disimpan sebagai "user:apiToken" (AES-256-GCM, AAD = workspace+connector)
   ├─ SSRF guard: safe_request(..., allow_private_hosts=workspace_allowlist, allow_http=private-only)
   ├─ POST {base_url}/job/<job>/build   (Basic auth)
   ├─ kalau 403 → ambil crumb /crumbIssuer/api/json → retry dengan X-Jenkins-Crumb
   ├─ audit: connector.build_triggered { job_name, http_status }
   └─ 202 { status: "queued", job_name, queue_url }
   ▼
[Jenkins] menjalankan job → pipeline memanggil scripts/ci/push-sca.mjs → SARIF masuk ke hub
   ▼
[UI] Scan Runs menampilkan run baru + verdict gate
```

## Keputusan teknis (dan alasannya)

| Keputusan | Pilihan | Alasan |
|---|---|---|
| Simpan job name di mana | `ci_connections.config_json.job_name` | tidak perlu migration, kolom JSON sudah ada |
| Format kredensial Jenkins | satu field `user:apiToken` | model hanya punya satu kolom token; format ini lazim dan eksplisit |
| Izin | `connectors:operate` | sudah ada di RBAC; Developer/Auditor tidak punya → 403 (bagus buat demo SoD) |
| HTTP vs HTTPS | `http://` hanya diizinkan bila host ada di allowlist workspace | Jenkins lokal `127.0.0.1:8080`; host publik tetap wajib HTTPS |
| Job folder | dukung `folder/job`, tiap segmen divalidasi regex, maksimal 3 segmen | mencegah path injection ke Jenkins API |
| CSRF crumb | retry sekali kalau 403 | Jenkins tertentu menolak POST tanpa crumb |
| Cooldown | tidak ada | aksi diinisiasi manusia + selalu diaudit |
| Timeout | 10 detik | Jenkins queue cepat; build-nya sendiri asinkron |

## Status HTTP yang dipetakan

| Kondisi | Respons hub |
|---|---|
| Jenkins 201/200 (queued) | 202 `{status: queued}` |
| Jenkins 401/403 (kredensial salah) | 502 `Jenkins menolak kredensial` |
| Jenkins 404 (job tidak ada) | 404 `Job tidak ditemukan` |
| Jenkins 5xx | 502 `Jenkins error` |
| Timeout / tidak bisa dihubungi | 504 / 502, pesan disanitasi |
| Token bukan format `user:token` | 400 |
| Provider bukan jenkins | 400 |
| Role tanpa `connectors:operate` | 403 |
| Connector milik tenant lain | 404 |

## File yang disentuh

**Backend**
- `app/services/connectors_service.py` — konstanta, decrypt token, parse kredensial, validasi job path, `trigger_connector_build()`, `job_name` di serialize
- `app/routes/settings_connectors.py` — `ConnectorTriggerRequest`, `POST /connectors/{id}/trigger`, `job_name` di create/patch
- `tests/test_connector_trigger.py` — 8 kasus (sukses, audit, non-jenkins, kredensial salah, job hilang, lintas tenant, role developer, token tanpa titik dua)

**Frontend**
- `app/dashboard/connectors/page.tsx` — tombol + dialog job name + toast + tampilkan job name di kartu
- `lib/i18n/dictionaries/slices/{en,id}.pagesD.ts` — 9 key baru

**Dokumentasi**
- `PANDUAN-PAKAI.md` — cara pakai tombol + format token
- `README.md` — bagian singkat "Trigger a build from the dashboard"

## Verifikasi (harus lulus sebelum dianggap selesai)

1. `pytest` penuh: 163 + 8 kasus baru, 0 gagal
2. `bunx tsc --noEmit` 0 error, `bun run lint` bersih, `bun run build` sukses
3. `node scripts/i18n-audit.mjs` 0 issue
4. Uji nyata: tambah connector `http://127.0.0.1:8080` + allowlist `127.0.0.1`, tekan tombol, dan
   Jenkins benar-benar membuat build baru (dibuktikan dari nomor build yang bertambah)
5. Jenkins pipeline tetap hijau

## Risiko

| Risiko | Mitigasi |
|---|---|
| Jenkins tolak 403 karena crumb | retry crumb otomatis |
| Token tidak ada di connector | 400 dengan pesan jelas, bukan 500 |
| SSRF guard memblokir localhost | allowlist workspace (bukan env global) supaya tetap aman di produksi |
| Demo gagal karena Jenkins mati | tombol Test di sebelahnya untuk bukti cepat; video cadangan |
