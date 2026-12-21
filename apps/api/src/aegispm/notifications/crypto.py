"""Slack secret envelope encryption, token fingerprinting, and structlog redaction (REQ-058)."""

from __future__ import annotations

import re
from typing import Any

from structlog.types import EventDict, WrappedLogger

from aegispm.shared.config import get_settings
from aegispm.shared.crypto import SecretCipher

SLACK_TOKEN_RE = re.compile(r"(xox[baprs]-[A-Za-z0-9-]+|xapp-[A-Za-z0-9-]+)")
_REDACTED_PLACEHOLDER = "[REDACTED_SLACK_TOKEN]"


def _resolve_key(key: str | None) -> str:
    resolved = key if key is not None else get_settings().app_encryption_key
    if not resolved:
        raise ValueError("APP_ENCRYPTION_KEY must be configured")
    return resolved


def encrypt_slack_token(plaintext: str, *, key: str | None = None) -> str:
    """Encrypt a raw Slack token into versioned Fernet envelope format (v1:<ciphertext>)."""
    cleaned = plaintext.strip()
    if not cleaned:
        raise ValueError("Slack token must not be empty")
    return SecretCipher(_resolve_key(key)).encrypt(cleaned)


def decrypt_slack_token(ciphertext: str, *, key: str | None = None) -> str:
    """Decrypt a versioned Slack token ciphertext back to plaintext."""
    return SecretCipher(_resolve_key(key)).decrypt(ciphertext)


def token_fingerprint(raw_token: str) -> str:
    """Return a display-safe masked token fingerprint (e.g. 'xoxb-...7f2a', <= 32 chars)."""
    cleaned = raw_token.strip()
    if not cleaned:
        return "****"
    dash_idx = cleaned.find("-")
    if dash_idx > 0 and cleaned[:dash_idx] in {"xoxb", "xoxa", "xoxp", "xoxr", "xoxs", "xapp"}:
        prefix = cleaned[: dash_idx + 1]
        tail = cleaned[-4:] if len(cleaned) >= len(prefix) + 4 else "****"
        return f"{prefix}...{tail}"[:32]
    if len(cleaned) >= 8:
        return f"{cleaned[:4]}...{cleaned[-4:]}"[:32]
    return "****"


def redact_slack_tokens(value: str) -> str:
    """Scrub any raw xox[baprs]-... or xapp-... token substrings from text."""
    return SLACK_TOKEN_RE.sub(_REDACTED_PLACEHOLDER, value)


def _scrub_nested(val: Any) -> Any:
    if isinstance(val, str):
        return redact_slack_tokens(val)
    if isinstance(val, dict):
        return {k: _scrub_nested(v) for k, v in val.items()}
    if isinstance(val, list):
        return [_scrub_nested(item) for item in val]
    if isinstance(val, tuple):
        return tuple(_scrub_nested(item) for item in val)
    return val


def scrub_slack_tokens(
    _logger: WrappedLogger,
    _method_name: str,
    event_dict: EventDict,
) -> EventDict:
    """Structlog processor that scrubs Slack bot/app tokens from every log field."""
    for k in list(event_dict.keys()):
        event_dict[k] = _scrub_nested(event_dict[k])
    return event_dict
