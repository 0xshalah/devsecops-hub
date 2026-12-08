---
title: "Runbook: Simulasi DR Game Day"
shortTitle: Runbook DR Game Day
summary: Latihan pemulihan bencana PostgreSQL dan penyimpanan objek berkala, kriteria lulus, serta RTO terukur lokal.
status: local
owner: Tim Infrastruktur & SRE
audience: Pemimpin insiden, operator basis data, operator aplikasi
lastVerifiedCommit: 877996c
---

## Tujuan dan Audiens {#purpose}

Jalankan simulasi pemulihan bencana ini setiap kuartal atau sebelum migrasi skema besar. Tujuannya adalah memverifikasi setiap perintah pemulihan di bawah tekanan waktu dan menemukan langkah tak terdokumentasi sebelum gangguan nyata terjadi.

> [!WARNING]
> **Transparansi status (`local`)**: Latihan DR lokal (`scripts/dr_drill.sh` dan game day 2026-12-08 terhadap `pg_dump` terenkripsi + stub penyimpanan lokal) mencatat **RTO DB 6 detik** dan **RTO logis total 10 detik**. Failover jaringan multi-host dan pemulihan bucket InsForge langsung belum diuji di host tunggal ini.

## Prasyarat {#prerequisites}

- Peran ditetapkan: Incident lead, Database operator, Application operator, dan Scribe.
- Cadangan PostgreSQL terenkripsi terbaru beserta berkas `.sha256` serta direktori cadangan penyimpanan objek (`backups/storage`).
- Nama basis data latihan baru yang bersih (`devsecops_dr_drill`); jangan pernah mengarah ke basis data aktif.

## Daftar Periksa Game Day dan Perintah {#checklist}

- Umumkan waktu mulai latihan (`T0`) dan catat jumlah baris sumber saat ini.
- Pulihkan dump terverifikasi terbaru ke basis data latihan baru (`RESTORE_CONFIRM=YES`).
- Bandingkan jumlah baris `workspaces`, `findings`, dan `audit_logs` terhadap sumber.
- Nyalakan backend sekunder mengarah ke DB hasil pulih lalu verifikasi `/api/v1/status` dan `db_up 1`.
- Jalankan dry-run dan pemulihan penyimpanan objek (`scripts/restore_storage.py`), lalu cek checksum SHA-256.
- Catat total RTO, hapus basis data latihan, dan putar seluruh kredensial sementara yang digunakan.

```bash title="Jalankan latihan DR lokal otomatis atau langkah verifikasi manual"
bash scripts/dr_drill.sh

# Kueri verifikasi manual pada basis data latihan sementara:
docker exec -i dsh-pg psql -U postgres -d devsecops_dr_drill -v ON_ERROR_STOP=1 -c \
  "SELECT 'workspaces' AS tbl, count(*) FROM workspaces
   UNION ALL SELECT 'findings', count(*) FROM findings
   UNION ALL SELECT 'audit_logs', count(*) FROM audit_logs;"
```

## Rollback dan Pembersihan Latihan {#rollback}

Karena latihan hanya berjalan pada basis data sementara (`devsecops_dr_drill` / `devsecops_dr_gameday`) dan port sekunder (`8001`), rollback cukup menghentikan proses backend sekunder lalu menghapus basis data latihan:

```bash title="Hapus basis data latihan sementara"
docker exec -i dsh-pg dropdb -U postgres --if-exists devsecops_dr_drill
```

## Jangan Lakukan Ini {#do-not-do-this}

> [!CAUTION]
> - **Jangan** mengarahkan backend produksi/staging aktif ke basis data latihan atau sebaliknya.
> - **Jangan** menjalankan latihan tanpa memverifikasi sidecar `.sha256` lebih dahulu.
> - **Jangan** meninggalkan basis data latihan atau kredensial sementara setelah game day selesai.

## Hasil yang Diharapkan dan Tautan Terkait {#expected-output}

```text title="Output latihan DR lokal terverifikasi"
source_counts=2,57,89
drill_counts=2,57,89
dr_drill_ok
```

- Dokumentasi terkait: [Cadangan & DR](/docs/backup-dr) dan [Runbook Cadangan & Pemulihan](/docs/runbooks-backup-restore).
- Verifikasi sumber: `docs/runbooks/dr-game-day.md` dan `scripts/dr_drill.sh`.
