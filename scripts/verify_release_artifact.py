#!/usr/bin/env python3
"""Verify Ed25519 release provenance signature, subject digests, and CycloneDX 1.5 SBOM (R1)."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
from pathlib import Path
import sys

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519


def verify_release_dir(artifact_dir: Path) -> tuple[bool, str]:
    required = ("release-manifest.json", "app-sbom.cdx.json", "provenance.json", "provenance.sig", "signing-public.pem")
    for name in required:
        if not (artifact_dir / name).is_file():
            return False, f"missing_artifact:{name}"

    prov_bytes = (artifact_dir / "provenance.json").read_bytes()
    try:
        sig_bytes = base64.b64decode((artifact_dir / "provenance.sig").read_text(encoding="utf-8").strip())
    except Exception as exc:
        return False, f"invalid_signature_encoding:{type(exc).__name__}"

    pub = serialization.load_pem_public_key((artifact_dir / "signing-public.pem").read_bytes())
    if not isinstance(pub, ed25519.Ed25519PublicKey):
        return False, "invalid_public_key_type"
    try:
        pub.verify(sig_bytes, prov_bytes)
    except InvalidSignature:
        return False, "ed25519_signature_mismatch"

    provenance = json.loads(prov_bytes.decode("utf-8"))
    if provenance.get("predicateType") != "https://slsa.dev/provenance/v1":
        return False, "unexpected_predicate_type"

    subjects = provenance.get("subject") or []
    subject_names = set()
    for subject in subjects:
        name = str(subject.get("name", ""))
        expected = str((subject.get("digest") or {}).get("sha256", ""))
        target = artifact_dir / name
        if not target.is_file():
            return False, f"missing_subject:{name}"
        actual = hashlib.sha256(target.read_bytes()).hexdigest()
        if actual != expected:
            return False, f"digest_mismatch:{name}"
        subject_names.add(name)

    if not {"release-manifest.json", "app-sbom.cdx.json"}.issubset(subject_names):
        return False, "incomplete_provenance_subjects"

    sbom = json.loads((artifact_dir / "app-sbom.cdx.json").read_text(encoding="utf-8"))
    if sbom.get("bomFormat") != "CycloneDX" or sbom.get("specVersion") != "1.5":
        return False, "invalid_sbom_format"
    comps = sbom.get("components") or []
    if len(comps) == 0:
        return False, "empty_sbom_components"

    manifest = json.loads((artifact_dir / "release-manifest.json").read_text(encoding="utf-8"))
    sha = str(manifest.get("git_sha", "unknown"))[:12]
    return True, f"verify_release_ok sha={sha} components={len(comps)} subjects={len(subjects)}"


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify signed release artifact bundle")
    parser.add_argument("--dir", required=True, help="Directory containing release-manifest.json, SBOM, provenance, signature")
    args = parser.parse_args()
    ok, message = verify_release_dir(Path(args.dir))
    stream = sys.stdout if ok else sys.stderr
    print(message, file=stream)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
