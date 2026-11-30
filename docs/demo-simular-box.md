# Demo: hub memicu Jenkins di mesin lain (Simular box)

Skenario ini membuktikan dua hal yang tidak terlihat kalau semuanya jalan di satu laptop:

1. Hub **memerintahkan** CI, bukan cuma menerima laporan.
2. Pipeline di mesin lain bisa **mengirim bukti balik** ke hub, dan hub tetap yang memutuskan gate.

Diuji pada: box Simular (`sbxdesk`, Ubuntu 24.04, Java 21) dengan Jenkins 2.5x, hub lokal di
Windows (`127.0.0.1:8000`), tunnel SSH ke serveo untuk dua arah.

## Arsitektur

```
[hub UI]  tombol "Jalankan build"
   │ POST /api/v1/connectors/{id}/trigger
   ▼
[hub backend :8000] ──HTTPS──► https://<jenkins>.serveousercontent.com ──► [box: Jenkins :8080]
                                                                              │ build step
                                                                              ▼
[hub backend :8000] ◄──HTTPS── https://<hub>.serveousercontent.com ◄───────────┘
   │ POST /api/v1/ingest/sarif
   ▼
[Scan Runs] run baru + gate WARN
```

## Kenapa tunnel, bukan cloudflared

Box tidak punya IP publik dan egress-nya lewat proxy HTTP `127.0.0.1:3128`. cloudflared butuh
koneksi TCP/UDP langsung ke edge-nya, jadi selalu gagal:

```
failed to request quick Tunnel: ... connect: network is unreachable
```

Yang bekerja: SSH reverse tunnel **lewat proxy itu** (`nc -X connect -x 127.0.0.1:3128`).

## Langkah reproduksi

1. **Hub**: jalankan backend (`uvicorn app.main:app --port 8000`).
2. **Tunnel hub** di mesin hub:
   ```bash
   bash scripts/demo/hub-tunnel.sh 8000
   cat scripts/demo/hub_url.txt      # https://<acak>.serveousercontent.com
   ```
3. **Token ingest** (48 jam, cukup untuk demo), disimpan di box:
   ```bash
   sudo tee /var/lib/jenkins/.dsh-token > /dev/null <<< "<JWT 48 jam>"
   sudo chown jenkins:jenkins /var/lib/jenkins/.dsh-token
   sudo chmod 600 /var/lib/jenkins/.dsh-token
   sudo cp /var/lib/jenkins/.dsh-token /tmp/.dsh-token   # agar supervisor bisa membacanya
   ```
4. **Job Jenkins** `devsecops-hub-ci` (freestyle), build step:
   ```sh
   cd "$WORKSPACE"
   sh /workspace/dsh-ingest-demo.sh
   ```
   Isi `/workspace/dsh-ingest-demo.sh` dari `scripts/demo/box-ingest-sarif.sh`, ganti `__HUB_URL__`.
5. **Tunnel Jenkins** di box: isi `scripts/demo/box-jenkins-tunnel.sh` dengan `__HUB_URL__`,
   `__CONNECTOR_ID__`, `__WORKSPACE_ID__`, salin ke `/workspace/jenkins-tunnel.sh`, lalu jalankan
   sekali dengan `setsid nohup sh /workspace/jenkins-tunnel.sh &`. Skrip ini:
   - menyalakan tunnel dan menulis URL ke `/workspace/jenkins_url.txt`
   - otomatis `PATCH` connector supaya `base_url` ikut URL baru (serveo mengganti URL tiap reconnect)
   - mem-ping tunnel hub tiap 45 detik supaya tidak dianggap idle
6. **Hub**: buat connector provider `jenkins`, token `admin:<password box>`, job `devsecops-hub-ci`.
   Setelah supervisor jalan, `base_url` akan mengisi sendiri.
7. Tekan **Jalankan build**, lalu cek:

   ```bash
   curl -u admin:<pw> https://<jenkins>.serveousercontent.com/job/devsecops-hub-ci/lastBuild/api/json
   curl -H "Authorization: Bearer <token>" -H "x-workspace-id: <ws>" \
        http://127.0.0.1:8000/api/v1/scan-runs?page_size=3
   ```

## Bukti yang sudah didapat

| Item | Nilai |
|---|---|
| Trigger dari hub | `202 queued`, `http_status 201`, `queue_url .../queue/item/N/` |
| Build di box | `#1`, `#3`, `#5` `SUCCESS` |
| Baris console | `DevSecOps Hub triggered build 5 at ...`, `ingest attempt 1: http=200` |
| Scan run di hub | `ci-ingest-worker · box-sca · box-5 · WARN · 2 findings` |
| Findings | `BOX-SCA-001` low/P3, `BOX-SCA-002` medium/P2 |
| Audit | `connector.build_triggered`, `metadata->>'queued' = true` |

## Masalah yang sudah ketemu (jangan diulang)

| Gejala | Sebab | Perbaikan |
|---|---|---|
| Tunnel balas 502 padahal backend hidup | ada lebih dari satu supervisor jalan, saling menimpa URL dan port forward | satu proses supervisor per ujung, cek dengan `wmic process where "name='bash.exe'" get commandline` |
| Tunnel balas 502 setelah backend restart | forward memakai `localhost:8000`, resolve ke `::1` sedangkan uvicorn hanya di `127.0.0.1` | forward eksplisit ke `127.0.0.1:PORT` |
| serveo menolak semua request | free tier men-throttle client setelah pemakaian berat | pindah ke `scripts/demo/hub-tunnel-lhr.sh` (localhost.run) |
| Build hijau tapi hasil tidak masuk | curl dalam build step tidak mewarisi proxy, atau tunnel hub sedang mati | skrip build mengekspor proxy sendiri dan mengantrekan payload ke `/workspace/pending-sarif` |
| Connector menunjuk URL mati | serveo mengganti URL tiap reconnect | supervisor mem-PATCH connector sendiri tiap URL berubah |

Kombinasi yang terbukti jalan: **hub tunnel pakai localhost.run** (`*.app.lhr.life`), **Jenkins
tunnel pakai serveo** (`*.serveousercontent.com`). Kalau salah satu provider throttled, ganti
provider untuk ujung itu saja.

## Batasan yang harus disebut saat presentasi

- URL serveo berganti setiap reconnect (gratis, tanpa akun). Supervisor menambal ini dengan
  `PATCH` connector otomatis, tapi kalau kedua tunnel mati bersamaan, demo perlu dijalankan ulang.
- Tunnel hanya untuk demo. Untuk produksi: Jenkins dengan domain sendiri + Cloudflare Tunnel
  bernama, atau controller yang memang bisa diakses publik.
- Token 48 jam disimpan di box. Di produksi, pakai kredensial jangka panjang yang dirotasi, bukan
  token milik user.
- `sarif_archive_status: failed` muncul karena arsip SARIF butuh storage InsForge; gate dan findings
  tetap dihitung.

## Kalau demo gagal di tengah jalan

1. `curl <hub_url>/health` dari mesin hub. Kalau gagal, jalankan ulang `hub-tunnel.sh`.
2. Di box: `cat /workspace/jenkins_url.txt`, lalu bandingkan dengan `base_url` connector di hub.
3. Build tetap hijau walau ingest gagal (skrip sengaja non-fatal), dan `box-sca.sarif` tersimpan
   untuk dikirim ulang manual.

## Sebelum demo (wajib)

```bash
bash scripts/demo/reset-tunnels.sh      # matikan supervisor ganda, nyalakan satu
cat scripts/demo/hub_url.txt            # URL hub yang baru
```

Lalu di box, samakan `HUB=` di tiga skrip (`jenkins-tunnel.sh`, `dsh-ingest-demo.sh`,
`flush-pending.sh`) dengan URL itu dan restart supervisor-nya. Dua supervisor per ujung adalah
penyebab 502 yang paling sering dan paling membingungkan.
