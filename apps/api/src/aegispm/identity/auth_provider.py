"""AuthProvider protocol and local Argon2id implementation."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.identity.models import User


@dataclass(frozen=True)
class Credentials:
    email: str
    password: str


@dataclass(frozen=True)
class AuthResult:
    user_id: uuid.UUID
    org_id: uuid.UUID
    email: str
    global_role: str


class AuthProvider(Protocol):
    async def authenticate(self, session: AsyncSession, credentials: Credentials) -> AuthResult | None: ...


class LocalPasswordAuthProvider:
    """MVP local email + Argon2id password authentication provider."""

    def __init__(self, verifier: object) -> None:
        self._verifier = verifier

    async def authenticate(self, session: AsyncSession, credentials: Credentials) -> AuthResult | None:
        user = await session.scalar(select(User).where(User.email == credentials.email.strip().lower()))
        if user is None:
            return None
        verify_fn = self._verifier
        if not callable(verify_fn) or not verify_fn(user.password_hash, credentials.password):
            return None
        return AuthResult(
            user_id=user.id,
            org_id=user.org_id,
            email=user.email,
            global_role=user.global_role,
        )
