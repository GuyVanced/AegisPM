"""Envelope encryption helpers keyed by APP_ENCRYPTION_KEY (Fernet v1: prefix)."""

from __future__ import annotations

from cryptography.fernet import Fernet


class SecretCipher:
    """Versioned symmetric encryption wrapper supporting zero-downtime key rotation."""

    PREFIX = "v1:"

    def __init__(self, key: str) -> None:
        if not key:
            raise ValueError("APP_ENCRYPTION_KEY must be configured")
        self._fernet = Fernet(key.encode("ascii"))

    def encrypt(self, plaintext: str) -> str:
        token = self._fernet.encrypt(plaintext.encode("utf-8")).decode("ascii")
        return f"{self.PREFIX}{token}"

    def decrypt(self, ciphertext: str) -> str:
        if not ciphertext.startswith(self.PREFIX):
            raise ValueError("Unsupported ciphertext version prefix")
        raw = ciphertext[len(self.PREFIX) :]
        return self._fernet.decrypt(raw.encode("ascii")).decode("utf-8")
