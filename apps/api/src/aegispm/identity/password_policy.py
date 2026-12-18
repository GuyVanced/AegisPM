"""NIST SP 800-63B aligned password validation with bundled offline common-password denylist."""

from __future__ import annotations

import pathlib
from functools import lru_cache

from aegispm.shared.errors import AegisError

_WORDLIST_PATH = pathlib.Path(__file__).resolve().parents[3] / "data" / "common_passwords.txt"


@lru_cache(maxsize=1)
def _load_common_passwords() -> frozenset[str]:
    if not _WORDLIST_PATH.is_file():
        return frozenset()
    return frozenset(
        line.strip().lower()
        for line in _WORDLIST_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    )


def validate_password_policy(password: str, *, email: str = "", display_name: str = "") -> None:
    if len(password) < 12 or len(password) > 128:
        raise AegisError(
            status=422,
            title="Invalid password",
            detail="Password must be between 12 and 128 characters.",
            error_code="PASSWORD_LENGTH_INVALID",
        )
    lowered = password.lower()
    if lowered in _load_common_passwords():
        raise AegisError(
            status=422,
            title="Weak password",
            detail="Password appears in the common password denylist.",
            error_code="PASSWORD_TOO_COMMON",
        )
    local_part = email.split("@", 1)[0].strip().lower() if "@" in email else ""
    if local_part and len(local_part) >= 3 and local_part in lowered:
        raise AegisError(
            status=422,
            title="Weak password",
            detail="Password cannot contain your email address.",
            error_code="PASSWORD_CONTAINS_IDENTITY",
        )
    for part in display_name.lower().split():
        if len(part) >= 3 and part in lowered:
            raise AegisError(
                status=422,
                title="Weak password",
                detail="Password cannot contain your display name.",
                error_code="PASSWORD_CONTAINS_IDENTITY",
            )
