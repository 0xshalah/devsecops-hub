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
