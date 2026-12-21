"""Idempotency-Key persistence & optimistic concurrency ETag helpers (REQ-039)."""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any, cast

from pydantic import BaseModel
from sqlalchemy import delete, select, text
from sqlalchemy.engine import CursorResult
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.shared.errors import AegisError
from aegispm.shared.models import IdempotencyKey

IDEMPOTENCY_HEADER: str = "Idempotency-Key"
DEFAULT_TTL: timedelta = timedelta(hours=24)
MAX_KEY_LENGTH: int = 128
MAX_ENDPOINT_LENGTH: int = 200
MAX_INT4_VERSION: int = 2_147_483_647
_ETAG_RE = re.compile(r'^(?:(?:W/)?"([0-9]+)"|([0-9]+))\Z')


@dataclass(frozen=True, slots=True)
class IdempotencyResult:
    status_code: int
    body: dict[str, Any] | None
    replayed: bool


def _json_default(value: Any) -> Any:
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, datetime):
        if value.tzinfo is not None and value.utcoffset() == timedelta(0):
            return value.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, bytes):
        return hashlib.sha256(value).hexdigest()
    raise TypeError(f"Unsupported type for idempotency payload hashing: {type(value).__name__}")


def compute_request_hash(payload: Any) -> str:
    """Compute a deterministic 64-char SHA-256 hex digest of a request payload."""
    if isinstance(payload, bytes):
        return hashlib.sha256(payload).hexdigest()
    if isinstance(payload, BaseModel):
        normalized: Any = payload.model_dump(mode="json")
    else:
        normalized = payload
    canonical = json.dumps(
        normalized,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=_json_default,
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def normalize_idempotency_key(raw_key: str | None) -> str | None:
    """Validate and trim an ``Idempotency-Key`` header value."""
    if raw_key is None:
        return None
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in raw_key):
        raise AegisError(
            status=400,
            title="Invalid Idempotency-Key",
            detail="Idempotency-Key header contains invalid control characters.",
            error_code="INVALID_IDEMPOTENCY_KEY",
        )
    key = raw_key.strip(" ")
    if not key:
        raise AegisError(
            status=400,
            title="Invalid Idempotency-Key",
            detail="Idempotency-Key header must not be blank.",
            error_code="INVALID_IDEMPOTENCY_KEY",
        )
    if len(key) > MAX_KEY_LENGTH:
        raise AegisError(
            status=400,
            title="Invalid Idempotency-Key",
            detail=f"Idempotency-Key header must not exceed {MAX_KEY_LENGTH} characters.",
            error_code="INVALID_IDEMPOTENCY_KEY",
        )
    return key


def _validate_endpoint(endpoint: str) -> str:
    cleaned = endpoint.strip()
    if not cleaned or len(cleaned) > MAX_ENDPOINT_LENGTH:
        raise ValueError(f"Idempotency endpoint must be 1..{MAX_ENDPOINT_LENGTH} characters")
    return cleaned


def _advisory_lock_id(actor_id: uuid.UUID, endpoint: str, key: str) -> int:
    digest = hashlib.sha256(f"aegispm\0idem\0{actor_id}\0{endpoint}\0{key}".encode()).digest()
    return int.from_bytes(digest[:8], byteorder="big", signed=True)


async def _acquire_key_lock(
    session: AsyncSession,
    *,
    actor_id: uuid.UUID,
    endpoint: str,
    key: str,
) -> None:
    lock_id = _advisory_lock_id(actor_id, endpoint, key)
    await session.execute(text("SELECT pg_advisory_xact_lock(:lock_id)"), {"lock_id": lock_id})


async def lookup_idempotency(
    session: AsyncSession,
    *,
    key: str,
    actor_id: uuid.UUID,
    endpoint: str,
    request_hash: str,
    now: datetime | None = None,
    lock: bool = True,
) -> IdempotencyResult | None:
    """Look up a cached idempotent response within its 24h TTL.

    - Returns ``IdempotencyResult(..., replayed=True)`` on exact payload hash match.
    - Raises ``AegisError(409)`` when the same key is replayed with a different hash.
    - Deletes and ignores an expired record so the key can be safely reused after TTL.
    """
    normalized_key = normalize_idempotency_key(key)
    assert normalized_key is not None
    normalized_endpoint = _validate_endpoint(endpoint)
    current_time = now or datetime.now(UTC)

    if lock:
        await _acquire_key_lock(
            session,
            actor_id=actor_id,
            endpoint=normalized_endpoint,
            key=normalized_key,
        )

    stmt = select(IdempotencyKey).where(
        IdempotencyKey.key == normalized_key,
        IdempotencyKey.actor_id == actor_id,
        IdempotencyKey.endpoint == normalized_endpoint,
    )
    existing = (await session.execute(stmt)).scalar_one_or_none()
    if existing is None:
        return None

    if existing.expires_at <= current_time:
        await session.delete(existing)
        await session.flush()
        return None

    if not hmac.compare_digest(existing.request_hash, request_hash):
        raise AegisError(
            status=409,
            title="Idempotency key conflict",
            detail="Idempotency-Key was already used with a different request payload.",
            error_code="IDEMPOTENCY_KEY_CONFLICT",
        )

    return IdempotencyResult(
        status_code=existing.response_status,
        body=existing.response_body_json,
        replayed=True,
    )


async def store_idempotency(
    session: AsyncSession,
    *,
    key: str,
    actor_id: uuid.UUID,
    endpoint: str,
    request_hash: str,
    response_status: int,
    response_body: dict[str, Any] | None,
    ttl: timedelta = DEFAULT_TTL,
    now: datetime | None = None,
) -> IdempotencyKey:
    """Persist an idempotency record for ``ttl`` (default 24h)."""
    normalized_key = normalize_idempotency_key(key)
    assert normalized_key is not None
    normalized_endpoint = _validate_endpoint(endpoint)
    current_time = now or datetime.now(UTC)

    record = IdempotencyKey(
        key=normalized_key,
        actor_id=actor_id,
        endpoint=normalized_endpoint,
        request_hash=request_hash,
        response_status=response_status,
        response_body_json=response_body,
        expires_at=current_time + ttl,
    )
    try:
        async with session.begin_nested():
            session.add(record)
            await session.flush()
        return record
    except IntegrityError as exc:
        stmt = select(IdempotencyKey).where(
            IdempotencyKey.key == normalized_key,
            IdempotencyKey.actor_id == actor_id,
            IdempotencyKey.endpoint == normalized_endpoint,
        )
        existing = (await session.execute(stmt)).scalar_one_or_none()
        if existing is None:
            raise exc
        if existing.expires_at <= current_time:
            await _acquire_key_lock(
                session,
                actor_id=actor_id,
                endpoint=normalized_endpoint,
                key=normalized_key,
            )
            existing = (await session.execute(stmt)).scalar_one_or_none()
            if existing is not None and existing.expires_at <= current_time:
                await session.delete(existing)
                await session.flush()
                replacement = IdempotencyKey(
                    key=normalized_key,
                    actor_id=actor_id,
                    endpoint=normalized_endpoint,
                    request_hash=request_hash,
                    response_status=response_status,
                    response_body_json=response_body,
                    expires_at=current_time + ttl,
                )
                session.add(replacement)
                await session.flush()
                return replacement
            if existing is None:
                replacement = IdempotencyKey(
                    key=normalized_key,
                    actor_id=actor_id,
                    endpoint=normalized_endpoint,
                    request_hash=request_hash,
                    response_status=response_status,
                    response_body_json=response_body,
                    expires_at=current_time + ttl,
                )
                session.add(replacement)
                await session.flush()
                return replacement
        if not hmac.compare_digest(existing.request_hash, request_hash):
            raise AegisError(
                status=409,
                title="Idempotency key conflict",
                detail="Idempotency-Key was already used with a different request payload.",
                error_code="IDEMPOTENCY_KEY_CONFLICT",
            ) from exc
        return existing


async def execute_idempotent(
    session: AsyncSession,
    *,
    key: str | None,
    actor_id: uuid.UUID,
    endpoint: str,
    payload: Any,
    action: Callable[[], Awaitable[tuple[int, dict[str, Any] | None]]],
    ttl: timedelta = DEFAULT_TTL,
    now: datetime | None = None,
) -> IdempotencyResult:
    """Execute ``action`` once per ``(key, actor_id, endpoint)`` within ``ttl``.

    When ``key`` is ``None``, executes ``action`` directly without caching.
    Callers must let the outer transaction commit after ``execute_idempotent``
    returns (``action`` should flush, not commit, so ``pg_advisory_xact_lock``
    remains held until the idempotency record is committed).
    """
    normalized_key = normalize_idempotency_key(key)
    if normalized_key is None:
        status_code, body = await action()
        return IdempotencyResult(status_code=status_code, body=body, replayed=False)

    request_hash = compute_request_hash(payload)
    cached = await lookup_idempotency(
        session,
        key=normalized_key,
        actor_id=actor_id,
        endpoint=endpoint,
        request_hash=request_hash,
        now=now,
        lock=True,
    )
    if cached is not None:
        return cached

    status_code, body = await action()
    stored = await store_idempotency(
        session,
        key=normalized_key,
        actor_id=actor_id,
        endpoint=endpoint,
        request_hash=request_hash,
        response_status=status_code,
        response_body=body,
        ttl=ttl,
        now=now,
    )
    return IdempotencyResult(
        status_code=stored.response_status,
        body=stored.response_body_json,
        replayed=False,
    )


async def purge_expired_idempotency_keys(
    session: AsyncSession,
    *,
    now: datetime | None = None,
) -> int:
    """Hard-delete expired ``idempotency_keys`` rows and return deleted count."""
    current_time = now or datetime.now(UTC)
    stmt = delete(IdempotencyKey).where(IdempotencyKey.expires_at <= current_time)
    result = cast(CursorResult[Any], await session.execute(stmt))
    return int(result.rowcount or 0)


def format_weak_etag(version: int) -> str:
    """Format an aggregate version as a weak ETag (``W/"<version>"``)."""
    if version < 1 or version > MAX_INT4_VERSION:
        raise ValueError(f"Aggregate version must be between 1 and {MAX_INT4_VERSION}")
    return f'W/"{version}"'


def parse_if_match_version(if_match: str | None) -> int | None:
    """Parse an ``If-Match`` header into an integer version in ``[1, 2^31-1]``."""
    if if_match is None:
        return None
    stripped = if_match.strip()
    match = _ETAG_RE.match(stripped)
    if match is None:
        raise AegisError(
            status=400,
            title="Invalid If-Match header",
            detail='If-Match header must be a valid version ETag (e.g. W/"1").',
            error_code="INVALID_IF_MATCH",
        )
    raw_digits = match.group(1) or match.group(2)
    version = int(raw_digits)
    if version < 1 or version > MAX_INT4_VERSION:
        raise AegisError(
            status=400,
            title="Invalid If-Match header",
            detail=f"Version must be between 1 and {MAX_INT4_VERSION}.",
            error_code="INVALID_IF_MATCH",
        )
    return version


def resolve_expected_version(if_match: str | None, body_version: int | None) -> int:
    """Resolve the expected optimistic-concurrency version from header and/or body."""
    header_version = parse_if_match_version(if_match)
    if body_version is not None and (body_version < 1 or body_version > MAX_INT4_VERSION):
        raise AegisError(
            status=400,
            title="Invalid version",
            detail=f"Version must be between 1 and {MAX_INT4_VERSION}.",
            error_code="INVALID_VERSION",
        )
    if header_version is not None and body_version is not None and header_version != body_version:
        raise AegisError(
            status=400,
            title="Conflicting version hints",
            detail="If-Match header version does not match request body version.",
            error_code="VERSION_MISMATCH",
        )
    resolved = header_version if header_version is not None else body_version
    if resolved is None:
        raise AegisError(
            status=400,
            title="Missing version precondition",
            detail="Provide either an If-Match header or a version field.",
            error_code="VERSION_REQUIRED",
        )
    return resolved
