---
title: Cadangan, Pemulihan & Pemulihan Bencana (DR)
shortTitle: Cadangan & DR
summary: Cadangan PostgreSQL terenkripsi, sinkronisasi manifes penyimpanan objek, pemulihan per tenant, dan simulasi DR lokal terukur.
status: local
owner: Tim Infrastruktur & Basis Data
audience: Operator basis data, SRE, auditor kepatuhan
lastVerifiedCommit: 510f572
---

## Tujuan dan Audiens {#purpose}

Panduan ini menjelaskan cara DevSecOps Hub mencadangkan PostgreSQL dan penyimpanan objek SARIF/SBOM, memverifikasi arsip melalui checksum SHA-256, memulihkan satu workspace tanpa kebocoran lintas tenant, dan mengukur waktu pemulihan lewat latihan DR lokal.

> [!WARNING]
> **Transparansi status (`local`)**: `pg_dump` terenkripsi, verifikasi checksum, pemangkasan pemulihan per tenant, dan latihan DR game day lokal (dengan RTO logis terukur **10 detik**) telah diimplementasikan serta diverifikasi pada `dsh-pg` lokal dan `scripts/dev/storage_stub.py`. WAL/PITR otomatis, failover lintas wilayah, dan pencadangan bucket InsForge langsung belum terverifikasi di host tunggal ini.

## Prasyarat {#prerequisites}

- Utilitas klien PostgreSQL 16 (`pg_dump`, `pg_restore`, `psql`) atau akses ke kontainer Docker `dsh-pg`.
- `openssl` tersedia di PATH ketika `BACKUP_REQUIRE_ENCRYPTION=1` diaktifkan.
- `BACKUP_ENCRYPTION_PASSPHRASE` disuntikkan hanya melalui variabel lingkungan atau secret manager (jangan simpan di skrip atau Git).

## Cakupan, Target RPO, dan Target RTO {#targets}

| Komponen | Mekanisme | Enkripsi & Integritas | Target RPO | Target RTO |
| --- | --- | --- | --- | --- |
| PostgreSQL (`devsecops`) | `scripts/backup_postgres.sh` (`pg_dump -Fc`) | AES-256-CBC PBKDF2 + `.sha256` | 24 jam (harian) | < 15 menit pemulihan logis |
| Penyimpanan objek (SARIF/SBOM) | `scripts/backup_storage.py` | Bucket SSE + manifes SHA-256 | 24 jam | < 30 menit pemulihan logis |
| Rahasia & `.env.prod` | Hanya melalui secret manager eksternal | KMS terkelola | 0 (deklaratif) | < 15 menit |

## Perintah Cadangan dan Pemulihan Per Tenant {#backup-commands}

```bash title="Jalankan cadangan PostgreSQL terenkripsi dan verifikasi TOC"
BACKUP_DOCKER_CONTAINER=dsh-pg PGUSER=postgres PGDATABASE=devsecops \
  BACKUP_DIR=backups BACKUP_RETENTION_DAYS=14 \
  BACKUP_REQUIRE_ENCRYPTION=1 BACKUP_VERIFY=1 \
  bash scripts/backup_postgres.sh
```

```bash title="Cadangkan penyimpanan objek dan jalankan pemulihan terbatasi satu tenant"
python scripts/backup_storage.py --out backups/storage
bash scripts/tenant_restore.sh <WORKSPACE_UUID> backups/devsecops-YYYYMMDDTHHMMSSZ.dump.enc
```

## Hasil yang Diharapkan {#expected-output}

- `backup_postgres.sh` menulis berkas `*.dump.enc` dan `*.sha256`, memperbarui `BACKUP_STATUS_FILE` secara atomik (terbaca di `/metrics` sebagai `backup_last_status 1`), serta menampilkan ukuran dan digest arsip.
- `tenant_restore.sh` memulihkan ke basis data sementara `devsecops_tenant_restore_*`, menjalankan `scripts/sql/tenant_prune.sql`, memverifikasi `foreign == 0` lewat `scripts/sql/tenant_verify.sql`, mengekspor dump hasil pangkas, lalu menghapus basis data sementara saat selesai.

## Mode Kegagalan dan Pemulihan {#failure-modes}

| Kegagalan | Penyebab | Pemulihan |
| --- | --- | --- |
| Skrip restore menolak berjalan | `RESTORE_CONFIRM=YES` tidak disetel atau nama DB target tidak sesuai pola sementara | Tetapkan `RESTORE_CONFIRM=YES` pada basis data baru; jangan pernah menimpa `devsecops` langsung. |
| Checksum `.sha256` tidak cocok | Berkas dump terpotong atau rusak | Jangan pulihkan arsip rusak; gunakan arsip terverifikasi sebelumnya. |
| Penyimpanan objek 404 setelah pemulihan DB | Dump SQL tidak berisi objek SARIF/SBOM | Jalankan `python scripts/restore_storage.py --from backups/storage --dry-run` lalu pulihkan secara nyata. |

## Catatan Keamanan, Tenant, dan Tautan Terkait {#security-and-links}

- Aturan pemangkasan tabel non-tenant (`auth.users`, `webhook_deliveries`, `threat_intel_cache`) dijaga oleh CI melalui `backend/tests/test_tenant_tables.py` agar pemulihan tenant tidak pernah membocorkan akun workspace lain.
- Runbook terkait: [Runbook Cadangan & Pemulihan](/docs/runbooks-backup-restore), [Runbook DR Game Day](/docs/runbooks-dr-game-day), dan [Runbook Kebijakan Migrasi](/docs/runbooks-migration-policy).
- Verifikasi sumber: `docs/runbooks/backup-restore.md` dan `docs/runbooks/dr-game-day.md`.
