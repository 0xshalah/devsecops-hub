# Audit fleksibilitas: sisa celah per halaman dan per tombol

Dokumen ini menjawab satu pertanyaan: kalau standar "fleksibel" dibuat lebih ketat dari tabel skor
sebelumnya, di mana saja masih ada celah? Tabel skor lama menilai enam kemampuan daftar (cari,
saring, urut, halaman, ekspor, atur). Audit ini menambah empat hal yang tidak masuk penilaian itu:
kerja di server atau di browser, ekspor atas seluruh hasil atau hanya halaman yang terbuka,
deep link, dan aksi per baris.

## Cara membaca skor

`S` = dikerjakan server, `K` = dikerjakan di browser setelah semua data diunduh, `-` = tidak ada.

Skor 10 berarti: cari, saring, urut, halaman, ekspor penuh, dan pengaturan (kolom/saved view/preferensi)
semuanya ada, bekerja di server, bisa di-deep-link, dan aksi per baris lengkap. Setiap kekurangan
dipotong dari 10 dan alasannya ditulis di bagian halaman.

## Matriks skor

| Halaman | Cari | Saring | Urut | Halaman | Ekspor | Atur | Deep link | Skor |
|---|---|---|---|---|---|---|---|---|
| Findings | S | S | S | S | S | S | ya | 9,5 |
| Scan Runs | S | S | S | S | S (cap 200) | S | tidak | 8,5 |
| Evidence | S | S | - | S | S | - | tidak | 7,5 |
| Overview | - | S | - | - | S (JSON) | - | sebagian | 7,0 |
| Connectors | S | S | - | S | - | - | tidak | 7,0 |
| MCP Tokens | K | K | K | K | K | - | tidak | 7,0 |
| Audit Logs | S | S | - | S | K (halaman ini) | S | tidak | 6,5 |
| Services | K | K | K | K | K | - | tidak | 6,5 |
| Profile | - | - | - | - | - | S | tidak | 6,5 |
| Settings | - | tab | - | - | - | S | tidak | 6,5 |
| Policy Gates | S | S | - | - | - | - | tidak | 6,0 |
| Supply Chain | S | S | - | - | - | - | tab saja | 6,0 |
| Notifications | - | S | - | - | - | - | tidak | 6,0 |
| Workspaces | - | - | - | - | - | sebagian | tidak | 6,0 |
| Shell (kbar + bell) | navigasi saja | - | - | - | - | - | - | 6,5 |
| Docs | - | - | - | - | - | - | ya | 5,5 |
| Login/Register/Setup | - | - | - | - | - | - | - | 6,0 |

## Detail per halaman

### Findings, 9,5

Sudah paling lengkap: 8 filter, 7 urutan, paging server, ukuran halaman, CSV atas seluruh hasil
(limit 5000), pilih kolom, saved view, triage massal, dan URL menyimpan filter.

Celah:
- Pilihan kolom disimpan per perangkat, bukan per saved view. Memanggil view orang lain tidak
  membawa pilihan kolomnya.
- "Pilih semua" hanya memilih baris di halaman ini; tidak ada "pilih semua yang cocok dengan filter".
- Tidak ada ekspor khusus baris yang dicentang.
- Nama saved view unik per workspace, bukan per user. Indeks `idx_saved_views_name`
  (`workspace_id, scope, lower(name)`) dan `create_view` sama-sama tidak melihat `user_id`, jadi dua
  user tidak bisa sama-sama punya view bernama "KEV overdue" walaupun view-nya privat. Perbaikan
  butuh migrasi indeks.
- Tombol "Bagikan" view belum ada di UI walaupun API mendukung `is_shared`.

### Scan Runs, 8,5

Filter service/gate/status/q/tanggal, tiga urutan, paging server, CSV, pilih kolom, saved view.

Celah:
- Tidak ada URL state. Reload atau kirim link ke rekan kehilangan semua filter. Halaman ini satu-satunya
  daftar besar yang tidak memakai `useSearchParams`.
- Ekspor dibatasi 200 baris di server (`page_size=200` di endpoint export) tanpa peringatan di UI.
- Deep link `run_id` tidak didukung. Kartu "recent gate runs" di Overview menuju
  `/dashboard/runs?run_id=...`, tetapi `/dashboard/runs` hanya redirect ke `/dashboard/scan-runs`
  dan membuang query-nya. Klik satu run berakhir di daftar tanpa fokus.
- Tidak ada aksi massal (tidak wajib untuk daftar read-only, tetapi "arsipkan" atau "ekspor yang
  dipilih" belum ada).

### Evidence, 7,5

Form ekspor (format, window, service), checksum, riwayat ekspor dengan filter aksi/pelaku dan paging 20.

Celah:
- Baris riwayat tidak bisa diklik. Artefak yang pernah diekspor tidak bisa diunduh ulang dari sini.
- Tidak ada filter tanggal pada riwayat, hanya aksi dan pelaku.
- Tidak ada ekspor CSV/JSON dari riwayat ekspor itu sendiri.
- Tidak ada jadwal ekspor berulang atau pengingat.
- Filter riwayat tidak masuk URL.

### Overview, 7,0

Window 30/90/180, filter service, refresh, unduh JSON, ekspor PDF/Markdown, realtime, drilldown bucket.

Celah:
- Dropdown service mengambil daftar dari `top_at_risk_services` yang ikut disaring oleh `service_id`.
  Setelah memilih satu service, pilihan service lain bisa hilang dari dropdown sehingga sulit
  berpindah lagi tanpa reload.
- Kartu KPI membuang konteks: kartu KEV menuju findings tanpa `service_id`/window, kartu SLA sama,
  dan kartu gate menuju `/dashboard/runs` yang redirect tanpa `run_id`.
- Tidak ada rentang tanggal kustom, hanya 30/90/180 hari.
- Tidak ada ekspor grafik (PNG/CSV), hanya JSON dan laporan evidence.
- Tidak ada tombol pause untuk realtime.

### Connectors, 7,0

Cari, filter provider, filter kesehatan, paging server 9/halaman, CRUD, Test, Sync, Run build.

Celah:
- Tidak ada urutan (nama, status kesehatan, terakhir sync).
- Tidak ada ekspor CSV.
- Tidak ada aksi massal (enable/disable, test semua).
- Filter tidak masuk URL.
- "Test" hanya per connector; tidak ada "test semua" atau "cek kesehatan sekarang".
- Rotasi token hanya lewat dialog edit, tidak ada tombol rotasi terpisah dengan konfirmasi.

### MCP Tokens, 7,0

Cari, filter status, urut nama/status/kedaluwarsa, paging 10, revoke massal, ekspor CSV.

Celah:
- Semua token diunduh dari server lalu dipotong di browser. Workspace dengan ratusan token membayar
  payload penuh setiap kali halaman dibuka.
- Tidak ada edit scope/expiry dan tidak ada rotate. Satu-satunya aksi hidup adalah revoke.
- Tidak ada pilih kolom atau saved view.
- Tidak ada URL state.
- Ekspor CSV dibuat di browser dari data yang sudah difilter (aman untuk metadata, tetapi bukan
  ekspor server untuk dataset besar).

### Audit Logs, 6,5

Filter aksi/pelaku/window di server, paging offset 100, total, pilih kolom, saved view, ekspor CSV/JSON.

Celah:
- Live tail memanggil `/audit-logs?limit=&offset=` tanpa filter. Begitu live tail aktif, daftar yang
  sudah disaring diganti data tanpa filter. Filter tampak berhenti bekerja.
- Ekspor CSV/JSON hanya berisi baris yang sedang dimuat (maksimal 100), bukan seluruh hasil filter.
- Tidak ada urutan (selalu terbaru) dan tidak ada pilihan ukuran halaman.
- Baris disaring dua kali: server memakai prefix `action`, browser memakai `includes`, dan window
  tanggal dihitung ulang saat data tiba. Baris di batas waktu bisa hilang dan `total` server tidak
  sama dengan jumlah yang tampil.
- Tombol "Next" bisa membuka halaman kosong saat total tepat kelipatan 100.
- Filter tidak masuk URL.

### Services, 6,5

Cari, filter exposure, urut nama/findings/KEV, pager 12, ekspor CSV, CRUD (create/update), run scan.

Celah:
- Semua service diunduh, lalu cari/saring/urut/paging dikerjakan di browser. `GET /services` tidak
  punya parameter `q`, `sort`, `page`, atau `exposure`.
- Tidak ada hapus service. Backend juga tidak punya `DELETE /services/{id}`, jadi service yang salah
  dibuat tidak bisa dibersihkan dari UI.
- Tidak ada aksi massal.
- Tidak ada saved view atau pilih kolom (kartu, bukan tabel).
- Tidak ada filter owner team atau verdict terakhir.
- URL tidak menyimpan filter.
- Label opsi urutan masih hardcoded Inggris (`name`, `open findings`, `open KEV`).

### Profile, 6,5

Edit nama/avatar URL, ganti password, cabut session (satu, perangkat lain, semua), preferensi
tampilan (densitas, halaman mendarat), daftar token CLI read-only.

Celah:
- Session tidak bisa dicari, disaring, diurutkan, atau dihalaman.
- Cabut satu session langsung jalan tanpa konfirmasi; hanya "cabut semua" yang punya dialog.
- Avatar hanya URL, tidak ada unggah.
- Tidak ada MFA/TOTP dan tidak ada alur lupa password.
- Tidak bisa ganti email dari halaman ini.
- Daftar token CLI hanya menampilkan prefix dan tautan ke halaman MCP.

### Settings, 6,5

Enam tab (general, RBVM, threat intel, security, notifications, members), simpan global, kembalikan
ke default, sync feed, retention cleanup, undang anggota, ubah peran, hapus anggota.

Celah:
- Simpan mengirim semua field yang boleh ditulis, bukan hanya yang berubah. Audit `changed_fields`
  jadi berisi field yang tidak berubah.
- Tidak ada indikator "belum disimpan" dan tidak ada peringatan saat meninggalkan halaman.
- Reset default hanya global untuk semua section yang boleh ditulis, tanpa konfirmasi dan tanpa
  pilihan per section.
- Undang anggota memakai UUID mentah, bukan pencarian email/nama.
- Daftar anggota tidak bisa dicari, disaring per peran, atau dihalaman.
- Timezone berupa input teks bebas, bukan picker dengan validasi.
- Webhook secret hanya ditampilkan masked; tidak ada tombol rotasi, hapus, atau kirim tes.
- Tidak ada ekspor/impor setelan JSON untuk backup.
- Tidak ada pencarian di dalam setelan.

### Policy Gates, 6,0

Cari, filter aktif/nonaktif, filter keputusan (block/allow), aksi massal enable/disable, CRUD policy,
edit ambang per policy.

Celah:
- Tidak ada urutan, paging, atau ekspor.
- Tidak ada riwayat evaluasi per policy. Filter `decision` berarti keputusan yang ditegakkan
  (fail-closed vs warn-only), bukan hasil run terakhir, karena evaluasi tidak menyimpan `policy_id`.
- Tidak ada duplikat/clone policy dan tidak ada impor/ekspor JSON policy.
- Aksi massal tidak memberi pesan gagal saat request ditolak.
- Filter tidak masuk URL.

### Supply Chain, 6,0

Tab search: q, ecosystem, license, service, KEV. Tab inventory: daftar dokumen SBOM + drawer.
Tab attestations: filter service/status/digest + KPI yang ikut filter.

Celah:
- Tab search tidak punya paging atau total. `limit=300` adalah batas keras tanpa "halaman berikutnya".
- Tab search tidak punya urutan atau ekspor CSV.
- Tab inventory tidak punya cari, saring, urut, paging (limit 50), atau ekspor. Hanya klik baris.
- Tab attestations tidak punya paging, urutan, atau ekspor.
- Tidak ada saved view; yang masuk URL hanya nama tab.
- Tidak ada unduh massal SBOM atau ekspor hasil pencarian.

### Notifications, 6,0

Filter jenis di server, tab semua/belum dibaca/sudah dibaca, tandai semua dibaca, buka notifikasi.

Celah:
- Tidak ada paging. Endpoint membatasi 50 item dan tidak punya `offset`, jadi notifikasi lama tidak
  bisa dijangkau.
- Tidak ada hapus di halaman ini, walaupun API `DELETE /notifications/{id}` ada dan bell sudah memakainya.
- Preferensi notifikasi (toast realtime, mute per jenis) dibaca bell tetapi tidak bisa diubah di UI
  mana pun. `PATCH /notifications/preferences` tidak dipanggil dari frontend.
- Hitungan tab "sudah dibaca" hanya menghitung 50 baris yang termuat.
- Tidak ada tandai belum dibaca dan tidak ada URL state.

### Workspaces, 6,0

Daftar workspace, pindah, ubah nama, buat workspace, ringkasan anggota + roster read-only.

Celah:
- Tidak ada cari, urut, atau paging untuk daftar workspace.
- Roster hanya bisa dilihat. Undang anggota, ubah peran, dan keluarkan anggota harus lewat Settings.
- Tidak ada "keluar dari workspace" atau hapus workspace.
- Tidak ada URL state.
- Ringkasan anggota tidak menampilkan nama/email, hanya UUID (sama seperti Settings).

### Shell: command palette dan notification bell, 6,5

Ctrl/Cmd+K membuka palette, shortcut `g` + huruf untuk navigasi, toggle tema, bell dengan mark read,
mark all, hapus, dan tab all/unread.

Celah:
- Palette hanya berisi navigasi dan beberapa aksi statis. Tidak ada pencarian entitas: findings,
  service, scan run, CVE, atau token.
- Tidak ada "recent" atau "sering dipakai".
- Tidak ada aksi langsung dari palette seperti "jalankan scan untuk service X" atau "ekspor findings".
- Nama aksi tema hardcoded Inggris (`Switch Theme`, `Toggle Dark/Light Mode`).
- Tidak ada shortcut `/` untuk fokus pencarian.
- Bell memuat preferensi tetapi tidak menyediakan cara mengubahnya.

### Docs, 5,5

Halaman statis dengan navigasi, copy code, dan shell yang sama.

Celah:
- Tidak ada pencarian dokumentasi.
- Tidak ada daftar isi per halaman; navigasi hanya daftar halaman di sidebar.
- Tidak ada versi dokumen atau penanda "terakhir diperbarui".
- Tidak ada umpan balik per halaman.

### Login/Register/Setup, 6,0

Email + password, SSO GitHub, OIDC, pesan error OAuth, invite required.

Celah:
- Tidak ada lupa password.
- Tidak ada MFA/TOTP.
- Tidak ada halaman penerimaan undangan yang menjelaskan workspace dan peran sebelum bergabung.

## Celah API yang membatasi UI

| Endpoint | Yang belum ada | Dampak |
|---|---|---|
| `GET /services` | `q`, `exposure`, `sort`, `page`, `total`, ekspor | Semua penyaringan di browser |
| `DELETE /services/{id}` | tidak ada endpoint | Service tidak bisa dihapus |
| `GET /mcp-tokens` | filter, sort, page, total | Semua token diunduh |
| `PATCH /mcp-tokens/{id}` | ubah scope/expiry | Tidak ada edit atau rotate |
| `GET /sbom/search` | `offset`, `total`, sort, ekspor | Hasil dibatasi 300, tanpa halaman |
| `GET /sbom/documents` | `q`, filter, sort, page, ekspor | Inventory dibatasi 50 |
| `GET /attestations` | `page`, `total`, sort, ekspor | Default 100, maks 200, tanpa halaman |
| `GET /notifications` | `offset`/`page`, total | Maksimal 50, tidak ada halaman |
| `GET /audit-logs` | `sort`, ekspor server | Ekspor hanya halaman terbuka |
| `GET /scan-runs/export` | ekspor tanpa cap | Hanya 200 baris |
| `GET /policies` | `page`, `sort`, ekspor | Daftar kecil, tetapi tidak bisa diatur |
| `GET /connectors` | `sort` | Urutan tetap created_at |
| `GET /profile/sessions` | filter/sort/page | Daftar session tumbuh tanpa kendali |
| `GET /workspaces/{id}/members` | `q`, `role`, `page` | Roster tidak bisa dicari |
| `GET /findings/export` | ekspor tanpa cap 5000 | Aman untuk sekarang, tetap cap tersembunyi |

## Peta tombol

Tombol yang ada tetapi lemah:

- Audit Logs: `Live tail` mengabaikan filter; `Unduh CSV` dan `Unduh JSON` hanya halaman ini.
- Overview: kartu KPI dan baris gate run membuang filter/`run_id`; `Unduh JSON` hanya format JSON.
- Settings: `Simpan Perubahan` mengirim semua field; `Kembalikan ke default` tanpa konfirmasi.
- Policy Gates: `Enable/Disable selected` tanpa pesan gagal.
- Supply Chain: `Cari` mengembalikan maksimal 300 baris tanpa paging.
- Profile: `Cabut` pada satu session langsung jalan.
- Notification bell: `Mark all read` ada, tetapi preferensi mute tidak punya tombol.

Tombol yang belum ada:

- Services: hapus service, aksi massal, ekspor server.
- MCP Tokens: edit scope/expiry, rotate.
- Scan Runs: salin link filter (URL state), ekspor penuh.
- Audit Logs: ekspor seluruh hasil filter, urutkan lama/baru, ukuran halaman.
- Evidence: unduh ulang artefak lama, filter tanggal, ekspor riwayat.
- Policy Gates: clone policy, riwayat evaluasi, ekspor JSON policy.
- Supply Chain: ekspor hasil pencarian, ekspor inventory, paging attestation.
- Notifications: hapus, tandai belum dibaca, setelan mute/toast.
- Workspaces: undang anggota, ubah peran, keluar workspace.
- Settings: reset per section, rotasi webhook, ekspor/impor setelan.
- Shell: pencarian entitas, aksi cepat (run scan, ekspor), item terakhir dibuka.
- Auth: lupa password, MFA.

## Urutan perbaikan yang disarankan

P0, bug yang membuat kontrol berbohong:
1. Audit live tail harus memakai query yang sama dengan filter.
2. Overview: dropdown service jangan menyusut; link run harus membawa `run_id` dan scan-runs harus
   membacanya.
3. Settings: kirim hanya field yang berubah agar audit jujur.
4. Saved view: keunikan nama per user, bukan per workspace.

P1, celah kemampuan:
5. Server-side untuk services, MCP tokens, inventory SBOM, attestations, notifications.
6. Ekspor penuh untuk audit, scan runs, policy, connectors.
7. Riwayat evidence: klik untuk unduh ulang, filter tanggal, ekspor CSV.
8. Preferensi notifikasi di UI.
9. Service delete + MCP token edit/rotate.
10. Undang anggota lewat email/pencarian, bukan UUID.

P2, konsistensi:
11. URL state untuk semua daftar.
12. Pencarian entitas di command palette.
13. Label Inggris hardcoded di tema dan urutan services.
14. Paging/urutan pada session, member, workspace.
