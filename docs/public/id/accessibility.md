---
title: Aksesibilitas & Navigasi Papan Ketik
shortTitle: Aksesibilitas
summary: Daftar periksa tinjauan WCAG 2.2 AA, standar navigasi keyboard, jaminan responsif 360px, dan batasan Wave 4.
status: partial
owner: Tim Pengalaman Frontend
audience: Engineer frontend, peninjau QA, auditor aksesibilitas
lastVerifiedCommit: 510f572
---

## Tujuan dan Audiens {#purpose}

Dokumen ini menetapkan standar verifikasi keyboard, manajemen fokus, pembaca layar, dan tampilan responsif bagi DevSecOps Hub, dengan penerapan penuh pada shell publik `/docs` serta daftar periksa operator untuk halaman dashboard.

> [!WARNING]
> **Transparansi status (`partial`)**: Shell `/docs` menyediakan tautan lewati-ke-konten, cincin fokus terlihat, `aria-current`, `aria-expanded`, focus trap drawer seluler, penutupan lewat tombol Escape, dan nol gulir horizontal pada lebar `360px` (terverifikasi pada browser nyata). Gate CI `@axe-core/cli` otomatis pada rute dashboard terautentikasi serta transkrip pembaca layar manual masih menjadi pekerjaan Wave 4 (`docs/runbooks/accessibility.md`).

## Prasyarat {#prerequisites}

- Instans frontend yang aktif (`http://127.0.0.1:3000` atau staging `http://127.0.0.1:3010`).
- Node 22+ untuk menjalankan `npx @axe-core/cli` saat tinjauan aksesibilitas rilis.

## Daftar Periksa Verifikasi dan Perintah {#a11y-checks}

| Dimensi | Standar | Status Saat Ini |
| --- | --- | --- |
| Skip link & hierarki heading | Satu `h1`, urutan `h2`/`h3` rapi, tautan lompat ke konten utama | Terimplementasi di `/docs` dan shell dashboard |
| Keyboard & manajemen fokus | Urutan Tab, cincin `:focus-visible`, focus trap modal/drawer, Escape mengembalikan fokus ke pemicu | Terimplementasi dan terverifikasi transkrip di `/docs` |
| Tata letak responsif | Nol gulir horizontal halaman pada `360px`, `768px`, `1280px`; tabel bergulir di wadahnya sendiri | Terverifikasi di `/docs` pada `360px`, `768px`, `1280px` |
| Atribut `<html lang>` dwibahasa | `lang="en"` atau `lang="id"` akurat sesuai cookie `dsh_locale` | Terimplementasi di `/docs`, landing, dan dashboard |
| Gate CI axe otomatis | `npx @axe-core/cli` pada rute terautentikasi | Direncanakan (Wave 4; dijalankan manual per rilis saat ini) |

```bash title="Jalankan pemeriksaan aksesibilitas rilis dengan axe-core CLI"
npx @axe-core/cli http://127.0.0.1:3010/docs --exit
npx @axe-core/cli http://127.0.0.1:3010/status --exit
```

## Hasil yang Diharapkan {#expected-output}

- Pengguna tanpa tetikus dapat membuka pencarian (`Ctrl+K` atau `/`), melompat ke salah satu dari 28 halaman dokumentasi, mengganti bahasa (`EN`/`ID`), menyalin Markdown halaman, serta membuka dan menutup drawer seluler dengan Escape sambil fokus kembali ke tombol menu.
- Pada lebar layar `360px`, `document.documentElement.scrollWidth <= window.innerWidth` terpenuhi pada seluruh halaman dokumentasi yang diuji.

## Mode Kegagalan dan Pemulihan {#failure-modes}

| Masalah | Kemungkinan Penyebab | Perbaikan |
| --- | --- | --- |
| Muncul scrollbar horizontal di `360px` | Tabel lebar atau URL/kode panjang di luar wadah gulir | Bungkus tabel dalam `overflow-x-auto` dan tambahkan `min-w-0` serta `break-words` pada elemen flex/grid. |
| Fokus hilang setelah menutup drawer seluler atau modal pencarian | Ref tombol pemicu tidak dikembalikan saat Escape/tutup | Simpan ref pemicu lalu panggil `triggerRef.current?.focus()` saat ditutup. |
| Pelafalan pembaca layar memakai bahasa keliru | `<html lang="en">` hardcoded saat `dsh_locale=id` | Baca `dsh_locale` di sisi server dan sinkronkan `document.documentElement.lang`. |

## Catatan Keamanan, Tenant, dan Tautan Terkait {#security-and-links}

- Jangan pernah melewati autentikasi cookie saat menguji `/dashboard/*` dengan pemindai aksesibilitas eksternal; jalankan `@axe-core/cli` hanya pada workspace uji lokal atau staging.
- Panduan terkait: [Pengantar](/docs/introduction) dan [Panduan Mulai Cepat](/docs/quickstart).
- Verifikasi sumber: `docs/runbooks/accessibility.md`.
