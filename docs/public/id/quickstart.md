---
title: Panduan Mulai Cepat
shortTitle: Mulai Cepat
summary: Jalankan seluruh stack (Postgres 16, migrasi, backend, frontend, dan Jenkins siap pakai) dengan satu perintah Docker Compose.
status: implemented
owner: Tim Rekayasa Platform
audience: Developer, engineer platform, evaluator capstone
lastVerifiedCommit: 66c1efa
---

## Tujuan dan Audiens {#purpose}

Panduan ini menyalakan stack DevSecOps Hub secara lengkap (PostgreSQL 16, migrasi SQL otomatis, backend FastAPI, frontend Next.js 16, dan Jenkins terkonfigurasi dengan job `devsecops-hub-ci` terdaftar otomatis) dari salinan repositori bersih memakai satu perintah Docker Compose.

> [!NOTE]
> `docker-compose.yml` ditujukan untuk evaluasi dan demo localhost (tanpa perlu berkas `.env`). Untuk latihan staging bertag tetap gunakan `compose.staging.yml` (`.env.staging.example`), sedangkan untuk produksi terbuka ke internet gunakan `compose.prod.yml` bersama `.env.prod` dan `Caddyfile` ber-TLS.

## Prasyarat {#prerequisites}

- Docker Engine dengan Compose v2 (`docker compose version`): tidak perlu memasang Python, Node, Bun, atau Jenkins di host untuk jalur all-in-one Docker.
- Opsional untuk pengembangan lokal tanpa kontainer: Python 3.12+ dan Bun 1.4+.

## Langkah Memulai Tanpa Setup Manual {#startup-steps}

1. Klon repositori dan jalankan seluruh stack tanpa menyunting `.env` secara manual:

```bash title="Satu perintah dari clone bersih (App + DB + Migrasi + Jenkins)"
git clone https://github.com/0xshalah/devsecops-hub.git
cd devsecops-hub
docker compose up -d --build
docker compose ps
```

2. Verifikasi backend, frontend, `/docs` dwibahasa, serta job Jenkins yang terdaftar otomatis:

```bash title="Verifikasi endpoint kesehatan dan pipeline Jenkins otomatis"
curl -fsS http://127.0.0.1:8000/api/v1/status
curl -fsS http://127.0.0.1:3000/status
curl -fsS http://127.0.0.1:3000/docs >/dev/null
curl -fsS -u admin:devsecops-local-demo http://127.0.0.1:8080/job/devsecops-hub-ci/api/json >/dev/null
```

3. Profil opsional (observability, MCP, DAST) atau reset basis data bersih:

```bash title="Aktifkan profil observability/MCP opsional atau reset volume bersih"
docker compose --profile observability --profile mcp up -d --build
docker compose down -v && docker compose up -d --build
```

## Hasil yang Diharapkan {#expected-output}

`docker compose ps` menampilkan `db` sehat (hanya jaringan internal, port `5432` tidak dibuka ke host), `migrate` selesai (`0`), `backend` sehat (`:8000`), `frontend` sehat (`:3000`), dan `jenkins` sehat (`:8080`):

```text title="Status layanan inti all-in-one yang sehat"
backend    Up (healthy)   0.0.0.0:8000->8000/tcp
db         Up (healthy)
frontend   Up (healthy)   0.0.0.0:3000->3000/tcp
jenkins    Up (healthy)   0.0.0.0:8080->8080/tcp
```

Buka `http://localhost:3000/setup` pada basis data baru untuk membuat akun Owner awal, telusuri `http://localhost:3000/docs`, atau masuk ke Jenkins di `http://localhost:8080` (`admin` / `devsecops-local-demo`) lalu jalankan `devsecops-hub-ci`.

## Mode Kegagalan dan Pemulihan {#failure-modes}

| Kegagalan | Penyebab | Perbaikan |
| --- | --- | --- |
| Port `8080`, `8000`, atau `3000` sudah dipakai di host | Layanan lokal lain atau Jenkins host sedang memakai port tersebut | Ganti port lewat `JENKINS_PORT=8081 docker compose up -d --build` (atau hentikan proses yang bentrok). |
| Kontainer `migrate` keluar bukan nol | Migrasi SQL terputus atau rusak | Periksa `docker compose logs migrate`; untuk reset demo bersih jalankan `docker compose down -v && docker compose up -d --build`. |
| Host Linux menolak akses socket Docker di Jenkins non-root | GID grup `/var/run/docker.sock` berbeda | Lewatkan `JENKINS_USER=1000:1000 DOCKER_GID=$(stat -c '%g' /var/run/docker.sock)` atau pakai bawaan demo localhost (`0:0`). |

## Catatan Keamanan, Tenant, dan Tautan Terkait {#security-and-links}

- PostgreSQL tidak pernah dibuka pada port host di `docker-compose.yml`; hanya layanan internal Compose yang menjangkau `db:5432`.
- Nilai bawaan demo (`COOKIE_SECURE=false`, kata sandi Jenkins localhost, dan `/var/run/docker.sock` di Jenkins demo) tidak pernah ada di `compose.prod.yml` (dijaga di CI oleh `backend/tests/test_deploy_guardrails.py`).
- Langkah berikutnya: [Hubungkan Coding Agent](/docs/connect-coding-agent), [Policy Gate CI/CD](/docs/ci-policy-gate), dan [Runbook Rilis](/docs/runbooks-release).
- Verifikasi sumber: `docker-compose.yml`, `compose.staging.yml`, dan `docs/runbooks/release.md`.
