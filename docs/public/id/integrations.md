---
title: Connector CI, Webhook, DLQ & Rotasi Rahasia
shortTitle: Integrasi
summary: Adapter terpadu Jenkins, GitHub Actions, dan GitLab CI, replay DLQ webhook, masa tenggang rotasi rahasia, dan SLO kesehatan.
status: implemented
owner: Tim Rekayasa Integrasi
audience: Engineer DevOps, engineer AppSec, operator platform
lastVerifiedCommit: 510f572
---

## Tujuan dan Audiens {#purpose}

DevSecOps Hub terhubung ke sistem CI/CD melalui registri adapter penyedia terpadu (`backend/app/connectors/registry.py`, kontrak `v1`) yang mendukung **Jenkins**, **GitHub Actions**, dan **GitLab CI**, lengkap dengan rotasi kredensial terenkripsi, percobaan ulang pengiriman webhook keluar dengan Dead-Letter Queue (DLQ), serta pemantauan SLO kesehatan connector.

> [!NOTE]
> Alur OAuth GitHub App dan GitLab Cloud langsung tidak diprovisi di lingkungan lokal ini; kontrak trigger, sinkronisasi, verifikasi webhook, dan pemetaan galat diverifikasi terhadap server stub lokal (`tests/test_provider_adapters.py`).

## Prasyarat {#prerequisites}

- Izin `connectors:write` dan `connectors:operate` (`Owner` atau `AppSec`).
- Endpoint CI tujuan wajib memakai HTTPS secara default (IP privat dan metadata diblokir oleh kebijakan SSRF).

## Endpoint Connector, Webhook, dan Rotasi {#integration-endpoints}

| Kapabilitas | Metode & Path | Kegunaan |
| --- | --- | --- |
| Kelola connector | `GET/POST /api/v1/connectors`, `POST /api/v1/connectors/{id}/test` | Mendaftarkan, menguji, menyinkronkan, dan memicu connector CI |
| SLO kesehatan connector | `GET /api/v1/connectors/health-slo` | Melihat rasio sukses probe, latensi, dan status degradasi |
| Putar rahasia connector | `POST /api/v1/connectors/{id}/rotate-secret` | Rotasi dengan masa tenggang rahasia ganda tanpa downtime pipeline |
| Cabut rahasia lama | `POST /api/v1/connectors/{id}/revoke-previous-secret` | Mencabut rahasia sebelumnya secara langsung setelah perpindahan |
| Webhook CI masuk | `POST /api/v1/webhooks/github`, `POST /api/v1/webhooks/gitlab` | Verifikasi tanda tangan/token constant-time + deduplikasi replay `409` |
| DLQ webhook keluar | `GET /api/v1/webhooks/deliveries`, `POST /api/v1/webhooks/deliveries/{id}/replay` | Meninjau pengiriman gagal, memproses retry, dan memutar ulang item DLQ |

```bash title="Putar rahasia connector dengan masa tenggang dan periksa DLQ webhook"
curl -fsS -X POST -b cookies.txt -H "Content-Type: application/json" \
  "{{ORIGIN}}/api/v1/connectors/<CONNECTOR_ID>/rotate-secret" \
  -d '{"new_secret":"replace_from_secret_manager","grace_hours":24}'

curl -fsS -b cookies.txt "{{ORIGIN}}/api/v1/webhooks/deliveries?status=dead_letter"
curl -fsS -X POST -b cookies.txt "{{ORIGIN}}/api/v1/webhooks/deliveries/<DELIVERY_ID>/replay"
```

## Hasil yang Diharapkan {#expected-output}

- Selama jendela masa tenggang rotasi, baik rahasia AES-256-GCM baru maupun rahasia sebelumnya tetap memverifikasi permintaan masuk sampai `grace_hours` habis atau `revoke-previous-secret` dipanggil.
- Pengiriman webhook keluar yang gagal mencoba ulang dengan exponential backoff sebelum masuk ke `dead_letter`, tempat operator dapat memutar ulang setelah penerima pulih.

## Mode Kegagalan dan Pemulihan {#failure-modes}

| Kegagalan | Penyebab | Pemulihan |
| --- | --- | --- |
| Status connector `auth_error` | Token API Jenkins atau PAT GitLab kedaluwarsa | Putar kredensial lewat `rotate-secret`, uji melalui `POST /api/v1/connectors/{id}/test`, lalu cabut rahasia lama. |
| Permintaan keluar diblokir galat SSRF | Tujuan mengarah ke IP loopback/RFC1918/metadata atau mengalihkan (`3xx`) | Gunakan endpoint HTTPS publik atau terdaftar; `safe_request` memblokir pengalihan dan IP metadata secara bawaan. |
| `409 Conflict` pada `/api/v1/webhooks/gitlab` | ID pengiriman duplikat dikirim ulang | Pertahanan anti-replay normal; tidak perlu tindakan kecuali pengirim terus mengulang ID yang sama. |

## Catatan Keamanan, Tenant, dan Tautan Terkait {#security-and-links}

- Rahasia connector dienkripsi memakai AES-256-GCM terikat AAD `(workspace_id, connector_id)` dan tidak pernah muncul di respons API maupun log.
- Setiap rotasi rahasia, pencabutan, dan replay DLQ menulis catatan permanen ke `audit_logs`.
- Panduan terkait: [Policy Gate CI/CD](/docs/ci-policy-gate), [Pemantauan](/docs/observability), dan [Jaminan Keamanan](/docs/security-assurance).
- Verifikasi sumber: `backend/app/routes/connector_ops.py`, `backend/app/routes/webhook_deliveries.py`, dan `backend/app/routes/webhooks.py`.
