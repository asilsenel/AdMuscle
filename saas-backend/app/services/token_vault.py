from __future__ import annotations

import base64
import os
from functools import lru_cache

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import Settings, get_settings


class TokenVaultError(RuntimeError):
    """Raised when token encryption configuration or operations fail."""


class TokenVault:
    def __init__(self, settings: Settings) -> None:
        if not settings.token_encryption_key:
            raise TokenVaultError(
                "TOKEN_ENCRYPTION_KEY is required to store OAuth credentials securely."
            )
        try:
            key = bytes.fromhex(settings.token_encryption_key)
        except ValueError as exc:
            raise TokenVaultError("TOKEN_ENCRYPTION_KEY must be a 64-character hex string.") from exc

        if len(key) != 32:
            raise TokenVaultError("TOKEN_ENCRYPTION_KEY must decode to exactly 32 bytes.")

        self._aesgcm = AESGCM(key)

    def encrypt(self, plaintext: str | None) -> str | None:
        if plaintext is None:
            return None
        nonce = os.urandom(12)
        ciphertext = self._aesgcm.encrypt(nonce, plaintext.encode("utf-8"), None)
        return base64.b64encode(nonce + ciphertext).decode("utf-8")

    def decrypt(self, encrypted: str | None) -> str | None:
        if encrypted is None:
            return None
        raw = base64.b64decode(encrypted.encode("utf-8"))
        nonce = raw[:12]
        ciphertext = raw[12:]
        plaintext = self._aesgcm.decrypt(nonce, ciphertext, None)
        return plaintext.decode("utf-8")


@lru_cache(maxsize=1)
def get_token_vault() -> TokenVault:
    return TokenVault(settings=get_settings())
