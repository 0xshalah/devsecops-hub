"""R1 tests: Immutable release manifest, CycloneDX 1.5 app SBOM, SLSA provenance, and Ed25519 signature verification."""

import json
from pathlib import Path
import subprocess
import sys

ROOT_DIR = Path(__file__).resolve().parents[2]
BUILD_SCRIPT = ROOT_DIR / "scripts" / "build_release_artifact.py"
VERIFY_SCRIPT = ROOT_DIR / "scripts" / "verify_release_artifact.py"


def test_build_and_verify_release_artifact_and_reject_tamper(tmp_path: Path):
    assert BUILD_SCRIPT.is_file(), "scripts/build_release_artifact.py is missing"
    assert VERIFY_SCRIPT.is_file(), "scripts/verify_release_artifact.py is missing"

    build = subprocess.run(
        [sys.executable, str(BUILD_SCRIPT), "--out-dir", str(tmp_path), "--ephemeral-key"],
        cwd=str(ROOT_DIR),
        capture_output=True,
        text=True,
        check=False,
    )
    assert build.returncode == 0, build.stderr + build.stdout

    sbom_path = tmp_path / "app-sbom.cdx.json"
    manifest_path = tmp_path / "release-manifest.json"
    prov_path = tmp_path / "provenance.json"
    sig_path = tmp_path / "provenance.sig"
    pub_path = tmp_path / "signing-public.pem"
    for p in (sbom_path, manifest_path, prov_path, sig_path, pub_path):
        assert p.is_file(), f"Missing release artifact {p.name}"

    sbom = json.loads(sbom_path.read_text(encoding="utf-8"))
    assert sbom["bomFormat"] == "CycloneDX"
    assert sbom["specVersion"] == "1.5"
    purls = {comp["purl"] for comp in sbom["components"]}
    assert any(p.startswith("pkg:pypi/fastapi@") for p in purls)
    assert any(p.startswith("pkg:npm/next@") for p in purls)

    prov = json.loads(prov_path.read_text(encoding="utf-8"))
    assert prov["predicateType"] == "https://slsa.dev/provenance/v1"
    subjects = {s["name"]: s["digest"]["sha256"] for s in prov["subject"]}
    assert "release-manifest.json" in subjects
    assert "app-sbom.cdx.json" in subjects

    # Clean verification passes
    verify_ok = subprocess.run(
        [sys.executable, str(VERIFY_SCRIPT), "--dir", str(tmp_path)],
        cwd=str(ROOT_DIR),
        capture_output=True,
        text=True,
        check=False,
    )
    assert verify_ok.returncode == 0, verify_ok.stderr + verify_ok.stdout
    assert "verify_release_ok" in verify_ok.stdout

    # Tampering SBOM must fail digest check
    orig_sbom = sbom_path.read_bytes()
    sbom_path.write_bytes(orig_sbom + b"\n")
    verify_bad_sbom = subprocess.run(
        [sys.executable, str(VERIFY_SCRIPT), "--dir", str(tmp_path)],
        cwd=str(ROOT_DIR),
        capture_output=True,
        text=True,
        check=False,
    )
    assert verify_bad_sbom.returncode != 0
    sbom_path.write_bytes(orig_sbom)

    # Tampering provenance must fail Ed25519 signature check
    orig_prov = prov_path.read_bytes()
    prov_path.write_bytes(orig_prov + b" ")
    verify_bad_sig = subprocess.run(
        [sys.executable, str(VERIFY_SCRIPT), "--dir", str(tmp_path)],
        cwd=str(ROOT_DIR),
        capture_output=True,
        text=True,
        check=False,
    )
    assert verify_bad_sig.returncode != 0
    prov_path.write_bytes(orig_prov)
