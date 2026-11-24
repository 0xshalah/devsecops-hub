import hashlib
import hmac

from cryptography.exceptions import InvalidTag
import pytest

from app.core.crypto import CredentialCipher, decode_key, generate_key, mask_secret
from app.core.ssrf import SSRFBlockedError, validate_connector_url
from app.core.webhook_auth import (
    DeliveryDeduplicator,
    WebhookAuthError,
    sign_ci_webhook,
    verify_ci_webhook,
    verify_github_signature,
)
from app.models.domain import build_scan_run_idempotency_key


def test_crypto_aes256_gcm_nonce_aad_and_versioning():
    k1 = decode_key(generate_key())
    k2 = decode_key(generate_key())
    cipher_v1 = CredentialCipher({"v1": k1}, active_version="v1")

    ct1 = cipher_v1.encrypt("ghs_secret_token_9a2f", workspace_id="ws_a", connector_id="ci_1")
    ct2 = cipher_v1.encrypt("ghs_secret_token_9a2f", workspace_id="ws_a", connector_id="ci_1")
    assert ct1.startswith("v1:") and ct2.startswith("v1:")
    assert ct1 != ct2  # 12-byte random nonce guarantees distinct ciphertexts
    assert cipher_v1.decrypt(ct1, workspace_id="ws_a", connector_id="ci_1") == "ghs_secret_token_9a2f"

    with pytest.raises(InvalidTag):
        cipher_v1.decrypt(ct1, workspace_id="ws_other", connector_id="ci_1")
    with pytest.raises(InvalidTag):
        cipher_v1.decrypt(ct1, workspace_id="ws_a", connector_id="ci_other")

    # Key rotation: v2 encrypts new values while still decrypting v1
    cipher_v2 = CredentialCipher({"v1": k1, "v2": k2}, active_version="v2")
    assert cipher_v2.decrypt(ct1, workspace_id="ws_a", connector_id="ci_1") == "ghs_secret_token_9a2f"
    ct_v2 = cipher_v2.encrypt("new_secret", workspace_id="ws_a", connector_id="ci_1")
    assert ct_v2.startswith("v2:")
    assert mask_secret("ghs_secret_token_9a2f") == "ghs_****9a2f"


@pytest.mark.parametrize("bad_ip", ["169.254.169.254", "::ffff:169.254.169.254", "fe80::1"])
def test_ssrf_permanently_blocks_metadata_even_with_allowlist(bad_ip):
    resolver = lambda _host, _port: [bad_ip]
    with pytest.raises(SSRFBlockedError):
        validate_connector_url(
            "https://metadata.internal/latest",
            allow_private_hosts=["metadata.internal", "169.254.0.0/16", "fe80::/10"],
            resolver=resolver,
        )


def test_ssrf_private_ip_policy_and_dns_pinning():
    priv_resolver = lambda _host, _port: ["10.20.30.40"]
    with pytest.raises(SSRFBlockedError):
        validate_connector_url("https://jenkins.internal/api/json", resolver=priv_resolver)

    # Allowed by explicit CIDR or hostname and pinned to resolved IP
    target = validate_connector_url(
        "https://jenkins.internal:8443/api/json",
        allow_private_hosts=["10.20.0.0/16"],
        resolver=priv_resolver,
    )
    assert target.pinned_ip == "10.20.30.40"
    assert target.pinned_url == "https://10.20.30.40:8443/api/json"
    assert target.host_header == "jenkins.internal:8443"

    with pytest.raises(SSRFBlockedError):
        validate_connector_url("http://jenkins.internal", allow_private_hosts=["jenkins.internal"], allow_http=False, resolver=priv_resolver)


def test_webhook_hmac_replay_window_and_github_delivery_dedup():
    body = b'{"build_id":"42"}'
    secret = "whsec_test_secret"
    now = 1_700_000_000
    sig = sign_ci_webhook(body, now - 120, secret)
    verify_ci_webhook(body, sig, now - 120, secret, now=now)

    with pytest.raises(WebhookAuthError):
        verify_ci_webhook(body, sig, now - 301, secret, now=now)
    with pytest.raises(WebhookAuthError):
        verify_ci_webhook(body, "sha256=deadbeef", now, secret, now=now)

    gh_sig = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    verify_github_signature(body, gh_sig, secret)
    with pytest.raises(WebhookAuthError):
        verify_github_signature(body, "sha256=wrong", secret)

    dedup = DeliveryDeduplicator(ttl_seconds=60)
    assert dedup.claim("gh-delivery-1", now=100.0) is True
    assert dedup.claim("gh-delivery-1", now=120.0) is False
    assert dedup.claim("gh-delivery-1", now=161.0) is True


def test_multi_scanner_idempotency_keys_do_not_collide():
    k_semgrep = build_scan_run_idempotency_key("ci_1", "42", "ABC123", "semgrep")
    k_trivy = build_scan_run_idempotency_key("ci_1", "42", "abc123", "trivy")
    k_gitleaks = build_scan_run_idempotency_key("ci_1", "42", "abc123", "gitleaks")
    k_retry = build_scan_run_idempotency_key("ci_1", "42", "abc123", " Semgrep ")

    assert len({k_semgrep, k_trivy, k_gitleaks}) == 3
    assert k_semgrep == k_retry
