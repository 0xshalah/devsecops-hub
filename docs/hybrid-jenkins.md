# Hybrid Jenkins targets

The hub can drive more than one Jenkins controller per workspace: a laptop controller on
`127.0.0.1`, a VPS controller over HTTPS, or a cloud controller behind a tunnel. One controller is the
workspace default; services may bind to a specific controller and job. Triggers walk the ordered list
and fail over only when the failure is definite.

## Resolution order

1. Explicit `connector_id` from the request.
2. `service_ci_targets` rows for the service, ordered by priority.
3. The workspace default connector.
4. Remaining active Jenkins connectors by priority, then creation time.

A fresh `auth_error` or `unreachable` health status is skipped unless the request sets `"force": true`
or every candidate is unhealthy. A binding whose connector was deleted falls back to the default
chain; a binding to an inactive connector fails with a visible reason instead of silently using
another controller.

## Failover rules

| Outcome | Retry next target? |
|---|---|
| Connection refused / DNS failure / connect timeout | Yes |
| SSRF policy blocked | Yes, and the attempt is reported as `blocked` |
| HTTP 401 or 403 | Yes |
| HTTP 404 job missing | Yes |
| HTTP 5xx | Yes |
| Read/write timeout after the request was sent | **No**. Status is `unknown`; the build may already be queued |

The no-retry rule for an ambiguous timeout is deliberate. Retrying could start the same pipeline
twice. The UI tells the operator to check Jenkins before pressing Force retry.

## API

| Method | Path | Permission |
|---|---|---|
| POST | `/api/v1/ci/trigger` | `scans:trigger` or `connectors:operate` |
| GET | `/api/v1/ci/targets` | `connectors:read` or `scans:read` |
| GET | `/api/v1/ci/triggers?limit=5` | `connectors:read` or `scans:read` |
| PUT | `/api/v1/services/{id}/ci-target` | `connectors:write` |
| DELETE | `/api/v1/services/{id}/ci-target?connector_id=...` | `connectors:write` |

A developer with only `scans:trigger` may trigger the configured target for a service. The same role
may not supply `connector_id`, `job_name`, or `strategy=explicit`; those requests are 403.

`POST /api/v1/ci/trigger` body:

```json
{
  "service_id": "…",
  "connector_id": null,
  "job_name": null,
  "strategy": "auto",
  "force": false,
  "parameters": {"SERVICE_NAME": "payments-api"}
}
```

`parameters` accepts at most 8 entries, names matching `^[A-Za-z_][A-Za-z0-9_]{0,63}$`, values up to
200 characters. They are URL-encoded into `buildWithParameters`. The repository Jenkinsfile consumes
`SERVICE_NAME`; `BRANCH` is sent by the service dialog but is ignored unless the job declares it.

Successful response (202):

```json
{
  "status": "queued",
  "connector_id": "…",
  "connector_name": "Jenkins Laptop",
  "environment": "local",
  "job_name": "devsecops-hub-ci",
  "queue_url": "http://127.0.0.1:8080/queue/item/42/",
  "attempts": [
    {"name": "Jenkins VPS", "status": "failed", "error": "Could not connect to Jenkins"},
    {"name": "Jenkins Laptop", "status": "queued", "http_status": 201}
  ]
}
```

Failure or ambiguous timeout returns HTTP 502 with the same body shape, `status` set to `failed` or
`unknown`, and every attempted target in `attempts`.

## Connector metadata

`ci_connections` now carries:

- `environment`: `local`, `vps`, or `cloud`
- `priority`: lower is tried first
- `is_default`: one row per workspace, enforced by a partial unique index
- `timeout_seconds`: per-target HTTP timeout, 1–120

Existing laptop URLs (`127.0.0.1`, `localhost`) are migrated to `environment = 'local'`; public
tunnels stay `cloud` until tagged. Existing `services.ci_connection_id` rows are copied into
`service_ci_targets` so old bindings keep working.

## Deployment recipes

### All local

1. Start Jenkins at `http://127.0.0.1:8080`.
2. Add `127.0.0.1` to Settings → private connector allowlist.
3. Connectors → Add Jenkins → base URL, `username:apiToken`, job, environment `local`, mark default.
4. Press Test; expect `healthy`.

### VPS Jenkins

1. Use an HTTPS URL with a valid certificate. The SSRF client does not offer a TLS-verify bypass.
2. Add the connector with environment `vps`, priority 10, and mark it default.
3. Add the laptop connector with priority 50.
4. If the VPS returns 502 or refuses connections, the router tries the laptop.

### Cloud hub to laptop Jenkins behind NAT

`127.0.0.1` from a cloud backend points at the cloud host, not the laptop. Expose the laptop with a
tunnel (Cloudflare Tunnel, Tailscale, or WireGuard) and register the public HTTPS URL. Keep Jenkins
authentication on. A pull agent is a separate future protocol; it is not part of this change.

### Health probe

`JENKINS_HEALTH_PROBE_SECONDS` defaults to `0` (off). `compose.prod.yml` sets `120`. The probe uses a
3-second timeout, updates `last_health_status` and `last_health_checked_at` without writing one audit
row per cycle, and never logs credentials. Statuses older than 300 seconds stop affecting eligibility.

## Verification

```bash
cd backend && <venv>/python -m pytest tests/test_jenkins_hybrid.py -q
cd frontend && bunx tsc --noEmit && bun run lint && bun run build
```

Manual: Connectors → Test → default badge → Services → CI target → Run scan. Then stop the default
controller and trigger again; the attempt list must show the failed target followed by the fallback.
