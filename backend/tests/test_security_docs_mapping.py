"""S1 tests: Verify formal threat model and OWASP ASVS 5.0 mapping reference real files and real pytest functions."""

from pathlib import Path
import re

ROOT_DIR = Path(__file__).resolve().parents[2]
THREAT_MODEL = ROOT_DIR / "docs" / "security" / "threat-model.md"
ASVS_MAP = ROOT_DIR / "docs" / "security" / "asvs-5-mapping.md"

_PATH_RE = re.compile(r"`((?:backend|scripts|mcp|migrations|ops)/[A-Za-z0-9_./-]+\.(?:py|mjs|sh|yml|sql))`")
_TEST_FN_RE = re.compile(r"`(test_[a-z0-9_]+)`")


def _all_test_function_names() -> set[str]:
    names: set[str] = set()
    rx = re.compile(r"^\s*(?:async\s+)?def\s+(test_[a-zA-Z0-9_]+)\s*\(")
    for path in (ROOT_DIR / "backend" / "tests").glob("*.py"):
        for line in path.read_text(encoding="utf-8").splitlines():
            m = rx.match(line)
            if m:
                names.add(m.group(1))
    return names


def test_formal_threat_model_covers_all_core_flows_and_trust_boundaries():
    assert THREAT_MODEL.is_file(), "docs/security/threat-model.md missing"
    text = THREAT_MODEL.read_text(encoding="utf-8")
    lower = text.lower()
    for required in ("stride", "mfa", "scim", "sarif", "ssrf", "mcp", "dsar", "trust boundaries", "known residual risks"):
        assert required in lower, f"Threat model missing required topic: {required}"
    existing_tests = _all_test_function_names()
    missing_tm_tests = sorted(set(_TEST_FN_RE.findall(text)) - existing_tests)
    assert not missing_tm_tests, f"Threat model references non-existent tests: {missing_tm_tests}"
    assert "No MFA or step-up authentication yet" not in text, "Stale residual risk in threat-model.md"
    assert "No SCIM; deprovisioning" not in text, "Stale SCIM risk in threat-model.md"


def test_asvs_5_mapping_references_real_files_and_existing_tests():
    assert ASVS_MAP.is_file(), "docs/security/asvs-5-mapping.md is missing"
    text = ASVS_MAP.read_text(encoding="utf-8")

    for chapter in ("V2", "V3", "V4", "V5", "V6", "V7", "V8", "V9", "V12", "V13", "V14"):
        assert chapter in text, f"ASVS 5.0 mapping missing chapter {chapter}"

    referenced_paths = set(_PATH_RE.findall(text))
    assert len(referenced_paths) >= 15, f"Expected >=15 concrete code references, got {len(referenced_paths)}"
    missing_files = [p for p in sorted(referenced_paths) if not (ROOT_DIR / p).is_file()]
    assert not missing_files, f"ASVS mapping references missing files: {missing_files}"

    referenced_tests = set(_TEST_FN_RE.findall(text))
    assert len(referenced_tests) >= 15, f"Expected >=15 pytest function references, got {len(referenced_tests)}"
    existing_tests = _all_test_function_names()
    missing_tests = sorted(referenced_tests - existing_tests)
    assert not missing_tests, f"ASVS mapping references non-existent pytest functions: {missing_tests}"
