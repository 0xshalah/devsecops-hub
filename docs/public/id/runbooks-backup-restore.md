---
title: "Runbook: Operasi Cadangan & Pemulihan"
shortTitle: Runbook Cadangan & Pemulihan
summary: Dump PostgreSQL terenkripsi, verifikasi SHA-256, pemulihan penyimpanan objek, pemangkasan per tenant, dan pagar keselamatan.
status: local
owner: Tim Infrastruktur & Basis Data
audience: Operator basis data, SRE
lastVerifiedCommit: 510f572
---

## Tujuan dan Audiens {#purpose}

Daftar periksa operasional untuk membuat cadangan logis PostgreSQL terenkripsi, memverifikasi checksum `.sha256` dan daftar TOC, memulihkan ke basis data sementara, menyinkronkan penyimpanan objek SARIF/SBOM, serta menjalankan pemulihan pangkas satu tenant.

> [!WARNING]
> Diverifikasi secara lokal pada Docker `dsh-pg` dan `scripts/dev/storage_stub.py`. WAL/PITR otomatis dan pencadangan bucket InsForge langsung tidak dijalankan pada lingkungan host tunggal ini.

## Prasyarat {#prerequisites}

- Akses ke kontainer `dsh-pg` atau `DATABASE_URL` berizin baca dan pulihkan.
- `BACKUP_ENCRYPTION_PASSPHRASE` diekspor dari secret manager saat `BACKUP_REQUIRE_ENCRYPTION=1`.

## Daftar Periksa Cadangan dan Pemulihan {#checklist}

- Pastikan berkas cadangan ada, ukurannya tidak nol, dan cocok dengan digest `.sha256`.
- Pastikan `pg_restore --list` menampilkan tabel aplikasi utama (`workspaces`, `findings`, `audit_logs`).
- Jalankan latihan pemulihan pada basis data sementara sebelum memercayai arsip.
- Cadangkan penyimpanan objek SARIF/SBOM secara terpisah (`scripts/backup_storage.py`), karena dump SQL tidak mencakup blob bucket.
- Pastikan `/metrics` melaporkan `backup_last_status 1` dan `backup_status_file_valid 1`.

```bash title="Buat cadangan terenkripsi dan uji pemulihan ke basis data sementara"
BACKUP_DOCKER_CONTAINER=dsh-pg PGUSER=postgres PGDATABASE=devsecops \
  BACKUP_DIR=backups BACKUP_RETENTION_DAYS=14 \
  BACKUP_REQUIRE_ENCRYPTION=1 BACKUP_VERIFY=1 \
  bash scripts/backup_postgres.sh

docker exec dsh-pg psql -U postgres -d postgres -c "CREATE DATABASE devsecops_restore_test;"
RESTORE_CONFIRM=YES RESTORE_DOCKER_CONTAINER=dsh-pg \
  TARGET_PGDATABASE=devsecops_restore_test PGUSER=postgres \
  bash scripts/restore_postgres.sh backups/devsecops-YYYYMMDDTHHMMSSZ.dump.enc
```

## Rollback dan Verifikasi Pemulihan {#rollback}

Jika pemulihan gagal di tengah jalan atau jumlah baris berbeda dari sumber, hapus basis data target sementara, pilih arsip terverifikasi sebelumnya, lalu uji terlebih dahulu dengan `RESTORE_DRY_RUN=1`:

```bash title="Verifikasi jumlah baris inti dan pulihkan penyimpanan objek"
docker exec dsh-pg psql -U postgres -d devsecops_restore_test -c \
  "SELECT 'workspaces', count(*) FROM workspaces UNION ALL SELECT 'findings', count(*) FROM findings UNION ALL SELECT 'audit_logs', count(*) FROM audit_logs;"

python scripts/restore_storage.py --from backups/storage --dry-run
python scripts/restore_storage.py --from backups/storage
```

## Jangan Lakukan Ini {#do-not-do-this}

> [!CAUTION]
> - **Jangan** menghapus atau melewati penjaga `RESTORE_CONFIRM=YES` di `scripts/restore_postgres.sh`.
> - **Jangan** memulihkan langsung menimpa basis data aktif `devsecops`; selalu pulihkan ke basis data baru lalu lakukan cutover secara sadar.
> - **Jangan** menanam `BACKUP_ENCRYPTION_PASSPHRASE` di dalam skrip shell, jadwal cron, atau commit Git.
> - **Jangan** berasumsi dump PostgreSQL ikut mencadangkan objek bucket SARIF/SBOM.

## Hasil yang Diharapkan dan Catatan Keamanan {#expected-output}

- Jumlah baris `workspaces`, `findings`, dan `audit_logs` sama persis dengan sumber (`2, 57, 89` pada latihan lokal).
- Ekspor satu tenant (`scripts/tenant_restore.sh <WORKSPACE_UUID>`) menjamin `foreign == 0` di seluruh tabel tenant dan membersihkan akun tenant lain dari `auth.users`.
- Dokumentasi terkait: [Cadangan & DR](/docs/backup-dr), [Runbook DR Game Day](/docs/runbooks-dr-game-day), dan [Runbook Kebijakan Migrasi](/docs/runbooks-migration-policy).
- Verifikasi sumber: `docs/runbooks/backup-restore.md`, `scripts/backup_postgres.sh`, dan `scripts/restore_postgres.sh`.
