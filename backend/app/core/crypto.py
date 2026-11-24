import base64
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

NONCE_BYTES = 12
KEY_BYTES = 32


def _build_aad(workspace_id: str, connector_id: str) -> bytes:
    if not workspace_id or not connector_id:
        raise ValueError("workspace_id and connector_id are required for AAD")
    return f"{workspace_id}:{connector_id}".encode("utf-8")


def decode_key(b64_key: str) -> bytes:
    raw = base64.urlsafe_b64decode(b64_key.encode("ascii"))
    if len(raw) != KEY_BYTES:
        raise ValueError(f"AES-256-GCM key must be {KEY_BYTES} bytes, got {len(raw)}")
    return raw


def generate_key() -> str:
    return base64.urlsafe_b64encode(os.urandom(KEY_BYTES)).decode("ascii")


class CredentialCipher:
    """Versioned AES-256-GCM cipher with per-encryption random 12-byte nonce and tenant AAD."""

    def __init__(self, key_ring: dict[str, bytes], active_version: str = "v1") -> None:
        if active_version not in key_ring:
            raise ValueError(f"Active key version '{active_version}' missing from key_ring")
        for ver, key in key_ring.items():
            if len(key) != KEY_BYTES:
                raise ValueError(f"Key '{ver}' must be {KEY_BYTES} bytes")
        self._keys = dict(key_ring)
        self._active = active_version

    def encrypt(self, plaintext: str, *, workspace_id: str, connector_id: str) -> str:
        nonce = os.urandom(NONCE_BYTES)
        aad = _build_aad(workspace_id, connector_id)
        ct = AESGCM(self._keys[self._active]).encrypt(nonce, plaintext.encode("utf-8"), aad)
        token = base64.urlsafe_b64encode(nonce + ct).decode("ascii")
        return f"{self._active}:{token}"

    def decrypt(self, ciphertext: str, *, workspace_id: str, connector_id: str) -> str:
        if ":" not in ciphertext:
            raise ValueError("Ciphertext missing key version prefix")
        version, payload = ciphertext.split(":", 1)
        if version not in self._keys:
            raise ValueError(f"Unknown key version: {version}")
        raw = base64.urlsafe_b64decode(payload.encode("ascii"))
        if len(raw) <= NONCE_BYTES:
            raise ValueError("Ciphertext payload too short")
        nonce, ct = raw[:NONCE_BYTES], raw[NONCE_BYTES:]
        aad = _build_aad(workspace_id, connector_id)
        pt = AESGCM(self._keys[version]).decrypt(nonce, ct, aad)
        return pt.decode("utf-8")


def mask_secret(secret: str, visible_prefix: int = 4, visible_suffix: int = 4) -> str:
    if not secret:
        return ""
    if len(secret) <= visible_prefix + visible_suffix:
        return "*" * len(secret)
    return f"{secret[:visible_prefix]}****{secret[-visible_suffix:]}"
