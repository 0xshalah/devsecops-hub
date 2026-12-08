---
title: Policy Gate CI/CD (Jenkins, GitHub Actions & GitLab CI)
shortTitle: Policy Gate CI/CD
summary: Tegakkan gerbang rilis fail-closed di Jenkins, GitHub Actions, atau GitLab CI dengan tanda tangan HMAC-SHA256 dan kontrak service_name.
status: implemented
owner: AppSec & Rekayasa Rilis
audience: Engineer DevOps, pengelola CI, engineer AppSec
lastVerifiedCommit: 877996c
---

## Tujuan dan Audiens {#purpose}

Sambungkan pipeline Jenkins, GitHub Actions, atau GitLab CI ke DevSecOps Hub agar setiap build mengunggah temuan SARIF 2.1.0 dan gagal secara aman (fail-closed) saat policy gate workspace menilai `FAIL` atau control plane tidak dapat dijangkau.

## Prasyarat {#prerequisites}

- Token CI/MCP workspace dengan cakupan `mcp:trigger` (`SCANS_TRIGGER`) yang disimpan sebagai rahasia CI (`DEVSECOPS_INGEST_KEY`).
- Rahasia penandatanganan webhook workspace yang dikonfigurasi di `/dashboard/settings` dan disimpan sebagai rahasia CI (`DEVSECOPS_WEBHOOK_SECRET`).
- `DEVSECOPS_HUB_URL` yang mengarah ke URL dasar control plane Anda.
- Laporan SARIF 2.1.0 hasil pemindaian (misalnya `semgrep.sarif`, `trivy.sarif`, `sca-python.sarif`, atau `sca-node.sarif`).

## Kontrak Header Anti-Replay HMAC-SHA256 {#hmac-contract}

Seluruh endpoint ingesti CI mendukung penandatanganan HMAC-SHA256 dengan toleransi selisih waktu 300 detik dan deduplikasi ID pengiriman persisten (ID pengiriman ulang ditolak dengan HTTP `409`).

| Header | Format Nilai | Kegunaan |
| --- | --- | --- |
| `Authorization` | `Bearer <DEVSECOPS_INGEST_KEY>` | Mengautentikasi kredensial CI workspace (`SCANS_TRIGGER`) |
| `X-DSH-Timestamp` | Detik epoch Unix (contoh `1764000000`) | Dibatasi jendela anti-replay `+/- 300s` |
| `X-DSH-Signature` | `sha256=<hex_hmac>` | `HMAC-SHA256(secret, "{timestamp}." + raw_body)` |
| `X-DSH-Delivery-Id` | UUIDv4 | Nonce idempotensi dan anti-replay sekali pakai (`409` jika diulang) |

## Langkah Ingesti Fail-Closed {#ci-gate-steps}

Gunakan `service_name` (slug layanan terbaca manusia seperti `devsecops-hub` atau `$GITHUB_REPOSITORY`) pada payload `/api/v1/ingest/sarif`.

> [!IMPORTANT]
> `service_name` adalah kontrak ingesti kanonis pada `backend/app/main.py` (`SarifIngestRequest`). Jangan kirim kolom UUID lama pada pipeline baru.

```python title="Langkah Gate Fail-Closed Bertanda Tangan HMAC (Python)"
import hashlib, hmac, json, os, sys, time, urllib.request, uuid

hub_url = os.environ["DEVSECOPS_HUB_URL"].rstrip("/")
ingest_key = os.environ["DEVSECOPS_INGEST_KEY"].strip()
secret = os.environ["DEVSECOPS_WEBHOOK_SECRET"].strip()

def signed_post(path: str, payload: dict) -> dict:
    body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    ts = str(int(time.time()))
    sig = "sha256=" + hmac.new(
        secret.encode("utf-8"),
        f"{ts}.".encode("ascii") + body,
        hashlib.sha256,
    ).hexdigest()
    req = urllib.request.Request(
        f"{hub_url}{path}",
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {ingest_key}",
            "X-DSH-Timestamp": ts,
            "X-DSH-Signature": sig,
            "X-DSH-Delivery-Id": str(uuid.uuid4()),
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))

res = signed_post("/api/v1/ingest/sarif", {
    "service_name": os.environ.get("SERVICE_NAME", "devsecops-hub"),
    "scanner_name": "semgrep",
    "external_run_id": os.environ.get("BUILD_NUMBER", "local-1"),
    "git_sha": os.environ["GIT_SHA"],
    "branch": os.environ.get("GIT_BRANCH", "main"),
    "sarif": json.load(open("semgrep.sarif", encoding="utf-8")),
})
if str(res.get("gate", {}).get("decision", "FAIL")).upper() == "FAIL":
    sys.exit(1)
```

Di Jenkins (`Jenkinsfile`), hasil SCA (`pip-audit` dan `bun audit`) dikonversi ke SARIF lalu dikirim melalui `scripts/ci/push-sca.mjs`:

```bash title="Pengiriman SARIF gate opsional di Jenkins"
node scripts/ci/push-sca.mjs \
  --hub "$DEVSECOPS_HUB_URL" \
  --token "$DEVSECOPS_INGEST_KEY" \
  --service "$SERVICE_NAME" \
  --dir backend/build-reports \
  --sha "$GIT_COMMIT"
```

## Hasil yang Diharapkan {#expected-output}

Saat seluruh policy gate workspace lulus, `/api/v1/ingest/sarif` mengembalikan HTTP `200` dengan jumlah temuan terdeduplikasi dan `gate.decision: "PASS"`. Jika terdapat temuan pemblokir (seperti CISA KEV aktif atau kebocoran rahasia), `gate.decision` bernilai `"FAIL"` dan tahap CI keluar dengan kode `1`.

## Mode Kegagalan dan Pemulihan {#failure-modes}

| Kode HTTP | Penyebab | Pemulihan |
| --- | --- | --- |
| `401 Unauthorized` | Selisih jam > 300 detik atau `DEVSECOPS_WEBHOOK_SECRET` keliru | Sinkronkan NTP runner CI dan cek ulang rahasia tanda tangan di `/dashboard/settings`. |
| `409 Conflict` | Nonce `X-DSH-Delivery-Id` dipakai ulang | Buat UUIDv4 baru untuk setiap percobaan pengiriman. |
| `413 Payload Too Large` | Ukuran berkas SARIF melebihi `MAX_SARIF_UPLOAD_BYTES` | Saring artefak build atau pisahkan unggahan per pemindai. |
| `422 Unprocessable Entity` | Karakter path traversal pada `scanner_name` atau JSON SARIF 2.1.0 tidak valid | Validasi output JSON dan gunakan nama pemindai alfanumerik (`semgrep`, `trivy`). |

## Catatan Keamanan, Tenant, dan Tautan Terkait {#security-and-links}

- Jangan pernah mencetak `DEVSECOPS_INGEST_KEY` atau `DEVSECOPS_WEBHOOK_SECRET` ke log CI; Jenkins dan GitHub Actions wajib menyembunyikannya sebagai kredensial rahasia.
- `scanner_name` divalidasi ketat untuk mencegah path traversal saat pengarsipan SARIF mentah ke penyimpanan objek.
- Panduan terkait: [SARIF, SBOM & Attestation](/docs/sarif-sbom-cosign), [RBVM & Policy Gates](/docs/rbvm-policy-gates), dan [Pipeline Capstone](/docs/capstone-pipeline).
- Verifikasi sumber: `Jenkinsfile`, `backend/app/main.py`, dan `scripts/ci/push-sca.mjs`.
