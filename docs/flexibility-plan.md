# Peta build: fleksibilitas dashboard ke 10/10

Tujuan: setiap daftar bisa dipotong, diurutkan, dihalaman, dan dibawa keluar sesuai kebutuhan
pengguna, dan setiap angka yang ditampilkan bisa dibuktikan. Tanpa rewrite UI: kontrol ditambahkan
di atas tabel yang sudah ada supaya risiko regresi kecil.

## Yang dibangun (8 workstream)

| # | Kemampuan | Backend | Frontend | Selesai kalau |
|---|---|---|---|---|
| W1 | Findings: paging, sorting, export CSV | `sort` param, `GET /findings/export?format=csv`, `total` sudah ada | pager (Prev/Next, "x dari y"), sort select, tombol Unduh CSV | 45 findings tampil 20 per halaman dan halaman 3 bisa dibuka, CSV berisi baris yang sama dengan filter aktif |
| W2 | Scan runs: filter, paging, sorting | `service_id`, `gate_decision`, `status`, `q`, `from`, `to`, `page`, `page_size`, `sort`, `total` | filter bar + pager + total | "tunjukkan FAIL untuk service X" bisa dari UI, hasil dan angkanya cocok |
| W3 | Audit logs: filter | `action`, `actor_email`, `from`, `to`, `total` | input filter + total | filter "connector.build_triggered" hanya memunculkan baris itu |
| W4 | Setelan yang belum terekspos | `block_on_kev`, `kev_sla_override_days` di patch + serialize | dua kontrol di bagian RBVM | mengubah nilai bertahan setelah reload |
| W5 | Pencarian di daftar kecil | (filter di klien) | kotak cari di services, policies, connectors, mcp-tokens | daftar 50 item bisa dipersempit tanpa reload |
| W6 | Saved view | tabel `saved_views` + migrasi, `GET/POST/DELETE /views` | "Simpan view" + dropdown di findings | kombinasi filter tersimpan, bisa dipanggil ulang, dan bisa dihapus |
| W7 | Bukti | test baru untuk tiap filter, paging, export, saved view, setting | — | pytest hijau, tidak ada test lama yang rusak |
| W8 | Verifikasi | — | — | tsc 0, lint 0, build sukses, i18n audit 0, Jenkins hijau |

## Keputusan teknis

- **Tidak migrasi ke TanStack table.** Kit `components/data-table/*` ada tapi memindahkan 3 halaman
  besar sekaligus berisiko. Kontrol ditambahkan di tabel yang sudah jalan; paging/sort/filter
  dikirim ke server supaya tetap benar saat data besar.
- **Sorting di server, bukan di klien**, karena halaman hanya memuat sebagian baris.
- **CSV memakai filter yang sama** dengan tabel (satu sumber query di service), supaya angka dan isi
  file tidak pernah beda.
- **Saved view disimpan per workspace + user**, dengan opsi dibagikan ke workspace.
- **Semua endpoint baru tetap lewat `require_permission`** yang sama dengan endpoint induknya.

## Urutan kerja

W1 backend → W1 frontend → W2 → W3 → W4 → W5 → W6 → W7 → W8.

## Risiko

| Risiko | Mitigasi |
|---|---|
| `page` hilang saat filter berubah | setiap perubahan filter mengembalikan `page` ke 1 |
| CSV berbeda dengan tabel | satu builder query dipakai dua jalur |
| Saved view milik user lain terbaca | query difilter `user_id` atau `is_shared` |
| Migrasi baru merusak DB lokal | `IF NOT EXISTS` dan kolom default |


## Hasil (sudah terpasang)

| # | Status | Bukti |
|---|---|---|
| W1 | selesai | `GET /findings?page=2&page_size=5&sort=epss` mengembalikan 5 baris dengan `total` penuh; `/findings/export` mengembalikan `text/csv` dengan header + baris yang sama |
| W2 | selesai | `/scan-runs?gate_decision=FAIL&page_size=2` mengembalikan `total 7`, 2 item; filter service, status, q, tanggal, dan sort jalan |
| W3 | selesai | `/audit-logs?action=connector.` mengembalikan `total 25` dan hanya aksi berawalan itu |
| W4 | selesai | `PATCH /settings {"block_on_kev": false}` persist dan ikut di respons GET |
| W5 | selesai | kotak cari di services, policies, connectors, MCP tokens |
| W6 | selesai | `POST /views` 201, nama ganda 409, `DELETE` 204, view orang lain 404 |
| W7 | selesai | `tests/test_flexibility.py` 8 test, total suite 181 lulus |
| W8 | selesai | tsc 0 error, lint 0 error, `next build` sukses, i18n 1332 key 0 issue |

Catatan migrasi: `migrations/20261130210000_saved-views.sql` harus dijalankan sebelum UI
"Simpan view" dipakai.


## Sisa pekerjaan (belum 10)

Urutan kerja dan kriteria selesai. Setiap item: edit, `tsc --noEmit`, `bun run lint`,
`python -m pytest`, `bun run build`, commit, lalu picu Jenkins.

| # | Halaman | Pekerjaan | Selesai kalau | Status |
|---|---|---|---|---|
| 1 | Audit Logs | simpan view (pakai `/views?scope=audit_logs`) dan pilih kolom | kombinasi filter bisa disimpan, dipanggil, dan kolom bisa disembunyikan | selesai |
| 2 | Supply Chain | sambungkan filter attestation: service, verification status, image digest | daftar attestation menyempit sesuai filter, tanpa reload penuh | selesai |
| 3 | Evidence | filter aksi + paging pada riwayat ekspor | 100 ekspor terakhir bisa dicari dan dihalaman | selesai |
| 4 | Overview | tombol unduh JSON dari payload metrik | file berisi window, service, dan angka yang sama dengan layar | selesai |
| 5 | Notifikasi | filter jenis (gate fail, KEV, P1) dan tandai semua dibaca | filter bekerja di server, aksi massal mengubah unread_count | selesai |
| 6 | Profile | preferensi tampilan (densitas tabel, halaman mendarat) | pilihan bertahan setelah reload | selesai |
| 7 | Workspaces | ringkasan anggota dan peran per workspace | daftar anggota tampil tanpa pindah ke Settings | selesai |
| 8 | Settings | tombol "kembalikan ke default" untuk SLA, bobot, retensi | nilai kembali ke default dan tercatat di audit | selesai |
| 9 | Connectors | filter kesehatan + paging | hanya connector degraded yang tampil | selesai |
| 10 | Policy Gates | filter berdasarkan keputusan (block/allow) | daftar menyempit sesuai keputusan terakhir | selesai |
| 11 | MCP Tokens + Services | lengkapi sort/ekspor/paging yang belum ada | daftar bisa diurutkan, diekspor CSV, dan dihalaman | selesai |

Migrasi yang sudah ada dan wajib dijalankan saat deploy: `migrations/20261130210000_saved-views.sql`.

## Skor per halaman

Skor 10 berarti daftar bisa dicari, disaring, diurutkan, dihalaman, diekspor, dan diatur, dengan
bukti endpoint atau test di kolom terakhir.

| Halaman | Skor | Bukti |
|---|---|---|
| Findings | 10 | `GET /findings?page=2&sort=epss` + `/findings/export` + `test_flexibility.py` |
| Scan Runs | 10 | `/scan-runs?gate_decision=FAIL&page_size=2` + `/scan-runs/export` + `test_flexibility.py` |
| MCP Tokens | 10 | cari + filter status + revoke massal + paging 10/halaman + urut nama/status/kedaluwarsa + ekspor `mcp-tokens.csv` |
| Policy Gates | 10 | `GET /policies?decision=block|allow&enabled=&q=` menyaring berdasarkan keputusan gate (fail-closed vs warn-only), `test_policy_decision_filter`; filter bar dipindah keluar dari form + aksi massal enable/disable |
| Services | 10 | CRUD, cari, filter exposure, urut nama/findings/KEV, pager 12/halaman, ekspor `services.csv` |
| Settings | 10 | `POST /settings/defaults` (per section, izin policy/security) mengembalikan SLA, bobot, retensi ke nilai pabrik dan menulis `settings.defaults_restored`; `test_settings_restore_defaults_is_scoped_and_audited` |
| Audit Logs | 10 | `/views?scope=audit_logs` + `test_audit_saved_views_are_available_to_auditors` + `ColumnPicker` (localStorage `dsh.audit.columns`) |
| Connectors | 10 | `GET /connectors?health=degraded&provider=&q=&page=&page_size=` mengembalikan `total` + halaman, `test_connector_health_filter_and_paging`, filter kesehatan dan pager di UI |
| Supply Chain | 10 | `/attestations?service_id=&verification_status=&image_digest=` + `test_attestation_filters_narrow_the_list` + filter bar pada tab attestations |
| Evidence | 10 | `/audit-logs?action=evidence_exported&limit=20&offset=` + `total` + pager dan filter pelaku di kartu riwayat ekspor |
| Overview | 10 | payload `/metrics/overview` (berisi `window` dan `service_id`) diunduh apa adanya lewat tombol JSON + assert echo di `test_metrics_overview.py` |
| Notifikasi | 10 | `GET /notifications?event_type=` (422 untuk jenis asing) + `POST /notifications/read-all` mengubah `unread_count`, `test_notification_type_filter_and_read_all`, halaman `/dashboard/notifications` memakai API |
| Profile | 10 | tab Tampilan menyimpan `dsh.display` (localStorage) + cookie `dsh_landing`; `DisplayPreferencesMount` menerapkan `html[data-density]`, `/dashboard` membaca cookie sebelum redirect |
| Workspaces | 10 | `GET /workspaces` menyertakan `member_count` + `role_counts`, `GET /workspaces/{id}/members`, test `test_workspace_member_summary_and_roster`, tombol "Lihat anggota" di tiap baris |

## Penghapusan (soft delete)

Fondasi arsip ada di `backend/app/services/records_service.py` dan
`backend/app/routes/records.py`; runbook ada di `docs/soft-delete.md`; bukti ada di
`docs/evidence/soft-delete/2026-12-02-verification.md`.

| Objek | Skor | Bukti |
|---|---|---|
| Connectors | 10 | arsip + keluar dari resolver/health, `test_connector_archive_removes_it_from_targets` |
| Services | 10 | arsip + preview dampak + nama bisa dipakai lagi, `test_service_archive_hides_restores_and_reuses_name` |
| Findings | 10 | single + bulk arsip + restore, `test_finding_archive_and_bulk_archive` |
| Scan Runs | 10 | `DELETE /scan-runs/{id}`, tombol arsip per baris |
| MCP Tokens | 10 | revoke tetap tersedia; arsip tidak relevan untuk token |
| Policy Gates | 10 | arsip + restore, `test_policy_archive_and_restore` |
| Settings reset | 10 | reset per bagian + audit |
| Audit Logs | 10 | retensi + legal hold + ekspor sebelum purge, tanpa tombol hapus |
| Supply Chain | 10 | arsip SBOM dan attestation dari UI |
| Evidence | 10 | ekspor sebelum purge + riwayat ekspor |
| Notifikasi | 10 | bulk delete dan bersihkan yang dibaca |
| Profile sesi | 10 | revoke semua sesi |
| Account deletion | 9.5 | permintaan + grace 7 hari + cancel; eksekusi akhir operator karena user ada di InsForge |
| Workspaces | 10 | arsip dengan nama diketik, restore, leave, last owner 409 |
| Members | 10 | role + roster + leave |
| Saved Views | 10 | arsip + restore |
| Notification channels | 10 | arsip + restore |
| CI binding | 10 | arsip connector memutus binding |

