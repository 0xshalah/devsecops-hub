"""Mint a local InsForge-shaped JWT and call the hub Jenkins trigger endpoint."""
import json
import sys
import time
import urllib.request
import uuid

import jwt

SECRET = "local-insforge-hs256-secret"
WS = "33ae34ae-df15-53ca-a71e-5c14b0bebcdd"
USER = "11111111-1111-4111-8111-111111111111"
CONNECTOR = "56c15566-a729-48e1-ac1d-73393e8992ce"

now = int(time.time())
token = jwt.encode(
    {
        "sub": USER,
        "sid": str(uuid.uuid4()),
        "jti": str(uuid.uuid4()),
        "ws": WS,
        "role": "owner",
        "email": "owner@devsecops.local",
        "type": "access",
        "iat": now,
        "exp": now + 3600,
    },
    SECRET,
    algorithm="HS256",
)

body = json.dumps({"job_name": "devsecops-hub-ci"}).encode()
req = urllib.request.Request(
    f"http://127.0.0.1:8000/api/v1/connectors/{CONNECTOR}/trigger",
    data=body,
    method="POST",
    headers={
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "x-workspace-id": WS,
    },
)
try:
    with urllib.request.urlopen(req, timeout=60) as resp:
        print(resp.status, resp.read().decode()[:800])
except urllib.error.HTTPError as exc:
    print("FAILED", exc.code, exc.read().decode()[:800])
    sys.exit(1)
