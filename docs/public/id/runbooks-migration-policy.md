---
title: "Runbook: Kebijakan Migrasi Basis Data"
shortTitle: Runbook Kebijakan Migrasi
summary: Aturan expand/contract tanpa downtime, skrip rollback wajib, checksum SHA-256 aman CRLF, dan dry-run transaksional.
status: implemented
owner: Rekayasa Basis Data & Backend
audience: Developer backend, peninjau basis data, engineer rilis
lastVerifiedCommit: 510f572
---

## Tujuan dan Audiens {#purpose}

Setiap perubahan skema PostgreSQL di DevSecOps Hub wajib menjaga kompatibilitas ke belakang saat rolling deploy maupun rollback darurat. CI menegakkan aturan ini secara otomatis lewat `backend/tests/test_migration_safety.py` dan `scripts/release_migration_gate.py`.

## Prasyarat {#prerequisites}

- Kontainer `dsh-pg` lokal berisi salinan hasil pemulihan (`devsecops_migration_drill`) untuk dry-run transaksional.
- Python 3.12 untuk menjalankan `scripts/migration_checksums.py` dan `scripts/release_migration_gate.py`.

## Daftar Periksa Expand/Contract dan Perintah {#checklist}

- **Expand (Rilis N)**: Tambahkan tabel (`CREATE TABLE IF NOT EXISTS`), kolom nullable atau ber-default cepat (`ADD COLUMN IF NOT EXISTS`), dan indeks non-blocking (`CREATE INDEX IF NOT EXISTS`).
- **Backfill**: Perbarui baris lama dalam batch terbatas (jangan pernah mengunci 100 ribu+ baris dalam satu transaksi).
- **Alihkan Bacaan (Rilis N+1)**: Baca skema baru hanya setelah paritas backfill terverifikasi.
- **Contract (Rilis N+2)**: Hapus kolom usang hanya setelah versi aplikasi lama tidak lagi mungkin di-rollback.
- Sertakan skrip rollback pasangan di `migrations/rollback/<YYYYMMDDHHMMSS>_<slug>.down.sql` yang diawali `-- rollback-for: <file>.sql` beserta catatan kehilangan data eksplisit.
- Perbarui dan verifikasi `ops/migrations-checksums.json`, lalu jalankan dry-run transaksional (`up` dan `down-up`).

```bash title="Perbarui checksum, jalankan gerbang migrasi rilis, dan uji dry-run transaksional"
python scripts/migration_checksums.py --update
python scripts/migration_checksums.py --verify
python scripts/release_migration_gate.py

MIGRATION_DRY_RUN_MODE=down-up \
  MIGRATION_ROLLBACK_FILE=migrations/rollback/20261205090000_platform-controls.down.sql \
  MIGRATION_DRY_RUN_DOCKER_CONTAINER=dsh-pg TARGET_PGDATABASE=devsecops_migration_drill PGUSER=postgres \
  bash scripts/migration_dry_run.sh migrations/20261205090000_platform-controls.sql
```

## Prosedur Rollback {#rollback}

Sebelum menjalankan berkas `.down.sql` pada basis data aktif:

1. Periksa legal hold workspace aktif (`GET /api/v1/platform/legal-holds`); hold aktif memblokir penghapusan tabel atau kolom destruktif.
2. Ekspor data terdampak sesuai catatan kehilangan data di bagian atas berkas `.down.sql`.
3. Uji berkas `.down.sql` pada salinan hasil pemulihan terlebih dahulu, lalu terapkan secara bersih dalam jendela pemeliharaan bila diperlukan.

## Jangan Lakukan Ini {#do-not-do-this}

> [!CAUTION]
> - **Jangan** mengubah berkas `migrations/*.sql` yang sudah diterapkan lalu menjalankan `--update` untuk menyembunyikan perubahan; selalu buat migrasi maju baru berstempel waktu.
> - **Jangan** meninggalkan klausa `IF NOT EXISTS` pada pernyataan `CREATE TABLE`, `CREATE INDEX`, atau `ADD COLUMN`.
> - **Jangan** mengganti nama atau menghapus kolom aktif pada rilis yang sama ketika pembacaan aplikasi dihapus.
> - **Jangan** menjalankan `CREATE INDEX CONCURRENTLY` di dalam blok transaksi `BEGIN`/`ROLLBACK`.

## Hasil yang Diharapkan dan Tautan Terkait {#expected-output}

- `scripts/migration_checksums.py --verify` keluar `0` dengan paritas SHA-256 ternormalisasi CRLF antara Windows dan Linux CI.
- `scripts/migration_dry_run.sh` mencetak `dry_run_ok mode=down-up` dan `dry_run_ok mode=up`.
- Dokumentasi terkait: [Runbook Rilis](/docs/runbooks-release), [Runbook Cadangan & Pemulihan](/docs/runbooks-backup-restore), dan [Tata Kelola Data](/docs/data-governance).
- Verifikasi sumber: `docs/runbooks/migration-policy.md`, `scripts/migration_dry_run.sh`, dan `ops/migrations-checksums.json`.
