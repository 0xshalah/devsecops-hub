#!/usr/bin/env python3
"""Build immutable release manifest, CycloneDX 1.5 app SBOM, SLSA v1.0 provenance, and Ed25519 signature (R1)."""

from __future__ import annotations

import argparse
import base64
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
from typing import Any
from urllib.parse import quote
from uuid import uuid4

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519

ROOT_DIR = Path(__file__).resolve().parents[1]
MANIFEST_INPUTS = (
    "backend/Dockerfile",
    "frontend/Dockerfile",
    "compose.prod.yml",
    "backend/requirements.txt",
    "frontend/package.json",
    "ops/migrations-checksums.json",
)
_REQ_RE = re.compile(r"^([A-Za-z0-9_.-]+)(?:\[[^\]]+\])?\s*==\s*([^\s;#]+)")


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _git_sha(root: Path) -> str:
    res = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=str(root),
        capture_output=True,
        text=True,
        check=False,
    )
    return res.stdout.strip() if res.returncode == 0 and res.stdout.strip() else "unknown"


def _inspect_docker_digest(image_ref: str) -> str | None:
    res = subprocess.run(
        ["docker", "image", "inspect", "--format", "{{.Id}}", image_ref],
        capture_output=True,
        text=True,
        check=False,
    )
    return res.stdout.strip() if res.returncode == 0 and res.stdout.strip() else None


def _parse_python_requirements(path: Path) -> list[dict[str, Any]]:
    components: list[dict[str, Any]] = []
    if not path.is_file():
        return components
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        match = _REQ_RE.match(line)
        if not match:
            continue
        name, version = match.group(1), match.group(2)
        norm = name.lower().replace("_", "-")
        components.append(
            {
                "type": "library",
                "name": norm,
                "version": version,
                "purl": f"pkg:pypi/{quote(norm)}@{quote(version)}",
                "scope": "required",
            }
        )
    return components


def _parse_npm_package_json(path: Path) -> list[dict[str, Any]]:
    components: list[dict[str, Any]] = []
    if not path.is_file():
        return components
    data = json.loads(path.read_text(encoding="utf-8"))
    for section, scope in (("dependencies", "required"), ("devDependencies", "optional")):
        deps = data.get(section) or {}
        for name, raw_ver in sorted(deps.items()):
            ver = str(raw_ver).lstrip("^~>=< ").strip() or "0.0.0"
            encoded_name = quote(name, safe="/@")
            components.append(
                {
                    "type": "library",
                    "name": name,
                    "version": ver,
                    "purl": f"pkg:npm/{encoded_name}@{quote(ver)}",
                    "scope": scope,
                }
            )
    return components


def _build_cyclonedx_sbom(root: Path, *, git_sha: str, built_at: str) -> dict[str, Any]:
    py_comps = _parse_python_requirements(root / "backend" / "requirements.txt")
    npm_comps = _parse_npm_package_json(root / "frontend" / "package.json")
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "serialNumber": f"urn:uuid:{uuid4()}",
        "version": 1,
        "metadata": {
            "timestamp": built_at,
            "component": {
                "type": "application",
                "name": "devsecops-hub",
                "version": git_sha[:12],
            },
            "tools": [{"vendor": "devsecops-hub", "name": "build_release_artifact.py", "version": "1.0.0"}],
        },
        "components": py_comps + npm_comps,
    }


def _load_or_generate_key(key_path: Path | None, ephemeral: bool) -> ed25519.Ed25519PrivateKey:
    if key_path is not None:
        loaded = serialization.load_pem_private_key(key_path.read_bytes(), password=None)
        if not isinstance(loaded, ed25519.Ed25519PrivateKey):
            raise ValueError("Signing key must be an Ed25519 private key in PEM format")
        return loaded
    if ephemeral:
        return ed25519.Ed25519PrivateKey.generate()
    raise ValueError("Specify --signing-key <pem> or --ephemeral-key")


def main() -> int:
    parser = argparse.ArgumentParser(description="Build immutable release artifact bundle with SBOM and Ed25519 provenance")
    parser.add_argument("--out-dir", default="artifacts/release", help="Output directory for release artifacts")
    parser.add_argument("--signing-key", default=None, help="Path to Ed25519 PEM private key (outside git)")
    parser.add_argument("--ephemeral-key", action="store_true", help="Generate in-memory ephemeral Ed25519 keypair")
    parser.add_argument("--image-ref", action="append", default=[], help="Optional local Docker image ref to record digest")
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    if not out_dir.is_absolute():
        out_dir = ROOT_DIR / out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    git_sha = _git_sha(ROOT_DIR)
    built_at = datetime.now(timezone.utc).isoformat()

    file_digests: dict[str, str] = {}
    for rel in MANIFEST_INPUTS:
        p = ROOT_DIR / rel
        if p.is_file():
            file_digests[rel] = _sha256_file(p)

    image_digests: dict[str, str] = {}
    for ref in args.image_ref:
        digest = _inspect_docker_digest(ref)
        if digest:
            image_digests[ref] = digest

    manifest = {
        "schema_version": "1.0",
        "project": "devsecops-hub",
        "git_sha": git_sha,
        "built_at": built_at,
        "files": file_digests,
        "container_images": image_digests,
    }
    manifest_path = out_dir / "release-manifest.json"
    manifest_bytes = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8")
    manifest_path.write_bytes(manifest_bytes)

    sbom = _build_cyclonedx_sbom(ROOT_DIR, git_sha=git_sha, built_at=built_at)
    sbom_path = out_dir / "app-sbom.cdx.json"
    sbom_bytes = (json.dumps(sbom, indent=2, sort_keys=True) + "\n").encode("utf-8")
    sbom_path.write_bytes(sbom_bytes)

    provenance = {
        "_type": "https://in-toto.io/Statement/v1",
        "subject": [
            {"name": "release-manifest.json", "digest": {"sha256": hashlib.sha256(manifest_bytes).hexdigest()}},
            {"name": "app-sbom.cdx.json", "digest": {"sha256": hashlib.sha256(sbom_bytes).hexdigest()}},
        ],
        "predicateType": "https://slsa.dev/provenance/v1",
        "predicate": {
            "buildDefinition": {
                "buildType": "https://devsecops-hub.local/release-artifact/v1",
                "externalParameters": {"git_sha": git_sha, "source": "git"},
            },
            "runDetails": {
                "builder": {"id": "devsecops-hub/build_release_artifact.py@v1"},
                "metadata": {"invocationId": str(uuid4()), "startedOn": built_at, "finishedOn": built_at},
            },
        },
    }
    prov_path = out_dir / "provenance.json"
    prov_bytes = (json.dumps(provenance, indent=2, sort_keys=True) + "\n").encode("utf-8")
    prov_path.write_bytes(prov_bytes)

    priv_key = _load_or_generate_key(Path(args.signing_key) if args.signing_key else None, args.ephemeral_key)
    signature = priv_key.sign(prov_bytes)
    (out_dir / "provenance.sig").write_text(base64.b64encode(signature).decode("ascii") + "\n", encoding="utf-8")
    pub_pem = priv_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    (out_dir / "signing-public.pem").write_bytes(pub_pem)

    print(
        f"release_artifact_built sha={git_sha[:12]} manifest_sha256={hashlib.sha256(manifest_bytes).hexdigest()[:16]} "
        f"sbom_components={len(sbom['components'])} out_dir={out_dir}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
