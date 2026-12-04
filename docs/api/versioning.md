# API v1 contract

## Versioning

- `/api/v1` is the stable surface. Additive fields are allowed; removing a field or changing its
  type requires a new major prefix.
- Deprecation: announce in `docs/api/CHANGELOG.md`, keep the old field for at least one minor
  release, and log a `Deprecation` header when it is practical.
- Error responses are not yet a single envelope: FastAPI returns `{"detail": ...}`. Clients must
  tolerate a string or a list in `detail`. A uniform envelope is an open Wave 4 item.
- Pagination is offset-based (`page`, `page_size`) for findings and scan runs. Cursor pagination is
  not implemented.

## Authentication

- Browser: HttpOnly session cookie.
- CI/MCP: `Authorization: Bearer dsh_mcp_...` with a minimum scope.
- Cron: `CRON_SECRET` on `/api/v1/cron/*`.

## Idempotency

`/api/v1/ingest/sarif` deduplicates by `(connector, external_run_id, commit, scanner)` and by
`X-DSH-Delivery-Id` when present. Other mutation endpoints do not accept an idempotency key yet;
clients should not retry a mutation blindly.

## Examples

```python
from sdk.python.devsecops_hub import Client

client = Client("http://127.0.0.1:8000")
print(client.status())
```

```ts
import { Client } from './sdk/typescript';

const client = new Client('http://127.0.0.1:8000');
await client.status();
```

## Open contract work

- Uniform error envelope with `code`, `message`, `request_id`, `details`.
- Idempotency keys for triage, archive, and purge.
- OpenAPI examples embedded in every route.
- Generated SDKs and contract tests that fail on breaking changes.
