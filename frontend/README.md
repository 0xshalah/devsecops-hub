# Frontend DevSecOps Hub

Aplikasi Next.js untuk dashboard CI build, temuan keamanan, dan dokumentasi bilingual.

## Jalankan lewat Docker

Cara paling mudah adalah dari root repo:

```bash
docker compose up -d --build
```

Lalu buka `http://localhost:3000`.

## Jalankan mode development

```bash
bun install
cp env.example.txt .env.local
bun dev
```

Frontend membutuhkan backend di `http://localhost:8000`. Nilai environment yang dipakai ada di `env.example.txt` dan `.env.local`.

## Perintah penting

```bash
bun run typecheck
bun run lint
bun run i18n:audit
bun run docs:audit
bun run readme:audit
```

## Dokumentasi

- [README utama](../README.md)
- [DEPLOYMENT.md](../DEPLOYMENT.md)
- [Arsitektur capstone](../docs/capstone/architecture.md)
- [Panduan rilis](../docs/runbooks/release.md)
