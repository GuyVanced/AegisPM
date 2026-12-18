"""Crypto and Argon2id password hashing unit tests."""

from __future__ import annotations

import pytest
from cryptography.fernet import Fernet

from aegispm.identity.service import hash_password, verify_password
from aegispm.shared.crypto import SecretCipher


def test_secret_cipher_round_trip() -> None:
    key = Fernet.generate_key().decode("ascii")
    cipher = SecretCipher(key)
    token = "-".join(["xoxb", "test", "roundtrip", "0001"])
    encrypted = cipher.encrypt(token)
    assert encrypted.startswith("v1:")
    assert token not in encrypted
    assert cipher.decrypt(encrypted) == token


def test_secret_cipher_rejects_bad_prefix() -> None:
    key = Fernet.generate_key().decode("ascii")
    cipher = SecretCipher(key)
    with pytest.raises(ValueError, match="Unsupported ciphertext version prefix"):
        cipher.decrypt("v0:invalid")


def test_argon2id_password_hashing() -> None:
    pw = "CorrectHorseBatteryStaple!2026"
    hashed = hash_password(pw)
    assert hashed.startswith("$argon2id$")
    assert verify_password(hashed, pw) is True
    assert verify_password(hashed, "wrong-password") is False
