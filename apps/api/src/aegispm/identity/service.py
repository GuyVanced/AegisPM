"""Identity service: Argon2id, sessions, PATs, lockout, one-time tokens, deactivation, preferences."""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from zoneinfo import available_timezones

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.audit.service import record_audit_event
from aegispm.identity.auth_provider import Credentials, LocalPasswordAuthProvider
from aegispm.identity.models import (
    ApiToken,
    OneTimeToken,
    Organization,
    User,
    UserIdentity,
    UserSession,
)
from aegispm.identity.password_policy import validate_password_policy
from aegispm.identity.schemas import BootstrapResult
from aegispm.shared.errors import AegisError

# OWASP recommended Argon2id baseline: m=19456 KiB, t=2, p=1
_PASSWORD_HASHER = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
MAX_CONCURRENT_SESSIONS = 10
SESSION_IDLE_HOURS = 12
SESSION_ABSOLUTE_DAYS = 14
LOCKOUT_THRESHOLD = 5
LOCKOUT_MINUTES = 15


def hash_password(plaintext: str) -> str:
    return _PASSWORD_HASHER.hash(plaintext)


def verify_password(password_hash: str, plaintext: str) -> bool:
    try:
        return _PASSWORD_HASHER.verify(password_hash, plaintext)
    except VerifyMismatchError:
        return False


def sha256_hex(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


async def ensure_org_and_admin(
    session: AsyncSession,
    *,
    org_name: str,
    org_slug: str,
    timezone: str,
    admin_email: str,
    admin_name: str,
    admin_password: str,
) -> BootstrapResult:
    """Idempotently create the default organization and initial ORG_ADMIN user."""
    org = await session.scalar(select(Organization).where(Organization.slug == org_slug))
    created_org = False
    if org is None:
        org = Organization(
            name=org_name,
            slug=org_slug,
            default_timezone=timezone,
            initialized_at=datetime.now(UTC),
        )
        session.add(org)
        await session.flush()
        created_org = True
    elif org.initialized_at is None:
        org.initialized_at = datetime.now(UTC)

    user = await session.scalar(select(User).where(User.org_id == org.id, User.email == admin_email.lower()))
    created_admin = False
    if user is None:
        user = User(
            org_id=org.id,
            email=admin_email.lower(),
            password_hash=hash_password(admin_password),
            display_name=admin_name,
            global_role="ORG_ADMIN",
            status="ACTIVE",
            timezone=timezone,
        )
        session.add(user)
        await session.flush()
        session.add(UserIdentity(user_id=user.id, provider="local", external_subject=admin_email.lower()))
        created_admin = True

    return BootstrapResult(
        org_id=org.id,
        admin_user_id=user.id,
        created_org=created_org,
        created_admin=created_admin,
    )


async def ensure_user(
    session: AsyncSession,
    *,
    org_id: object,
    email: str,
    display_name: str,
    global_role: str,
    status: str,
    password: str,
    timezone: str = "Asia/Kathmandu",
    slack_user_id: str | None = None,
) -> bool:
    """Idempotently create a baseline user record if absent. Returns True if created."""
    oid = org_id if isinstance(org_id, uuid.UUID) else uuid.UUID(str(org_id))
    existing = await session.scalar(select(User).where(User.org_id == oid, User.email == email.lower()))
    if existing is not None:
        return False
    u = User(
        org_id=oid,
        email=email.lower(),
        password_hash=hash_password(password),
        display_name=display_name,
        global_role=global_role,
        status=status,
        timezone=timezone,
        slack_user_id=slack_user_id,
    )
    session.add(u)
    await session.flush()
    session.add(UserIdentity(user_id=u.id, provider="local", external_subject=email.lower()))
    return True


async def authenticate_and_create_session(
    session: AsyncSession,
    *,
    email: str,
    password: str,
    ip_address: str | None,
    user_agent: str | None,
    request_id: str | None,
) -> tuple[User, UserSession, str]:
    """Authenticate local user, enforce lockout, cap sessions, and return (user, session, raw_cookie)."""
    now = datetime.now(UTC)
    normalized_email = email.strip().lower()
    user = await session.scalar(select(User).where(User.email == normalized_email))

    if user is not None and user.locked_until is not None and user.locked_until > now:
        raise AegisError(
            status=429,
            title="Account temporarily locked",
            detail="Too many failed login attempts. Try again later.",
            error_code="ACCOUNT_LOCKED",
        )

    if user is not None and user.status != "ACTIVE":
        raise AegisError(
            status=401,
            title="Authentication failed",
            detail="Invalid email or password.",
            error_code="INVALID_CREDENTIALS",
        )

    provider = LocalPasswordAuthProvider(verify_password)
    auth_res = await provider.authenticate(session, Credentials(email=normalized_email, password=password))
    if auth_res is None or user is None:
        if user is not None:
            user.failed_login_count += 1
            if user.failed_login_count >= LOCKOUT_THRESHOLD:
                user.locked_until = now + timedelta(minutes=LOCKOUT_MINUTES)
                await record_audit_event(
                    session,
                    org_id=user.org_id,
                    actor_id=user.id,
                    actor_ip=ip_address,
                    request_id=request_id,
                    action="auth.account_locked",
                    resource_type="user",
                    resource_id=str(user.id),
                    after_json={"failed_login_count": user.failed_login_count},
                )
            await session.commit()
        raise AegisError(
            status=401,
            title="Authentication failed",
            detail="Invalid email or password.",
            error_code="INVALID_CREDENTIALS",
        )

    user.failed_login_count = 0
    user.locked_until = None

    # Enforce max 10 active sessions per user (evict oldest)
    active_sessions = list(
        (
            await session.scalars(
                select(UserSession)
                .where(
                    UserSession.user_id == user.id,
                    UserSession.revoked_at.is_(None),
                    UserSession.expires_at > now,
                )
                .order_by(UserSession.created_at.asc())
            )
        ).all()
    )
    while len(active_sessions) >= MAX_CONCURRENT_SESSIONS:
        oldest = active_sessions.pop(0)
        oldest.revoked_at = now

    raw_token = secrets.token_urlsafe(32)
    csrf_token = secrets.token_urlsafe(24)
    user_session = UserSession(
        user_id=user.id,
        token_hash=sha256_hex(raw_token),
        csrf_token=csrf_token,
        ip_address=ip_address,
        user_agent=(user_agent or "")[:255] or None,
        expires_at=now + timedelta(days=SESSION_ABSOLUTE_DAYS),
        last_used_at=now,
    )
    session.add(user_session)
    await session.flush()

    await record_audit_event(
        session,
        org_id=user.org_id,
        actor_id=user.id,
        actor_ip=ip_address,
        request_id=request_id,
        action="auth.login",
        resource_type="session",
        resource_id=str(user_session.id),
    )
    await session.commit()
    return user, user_session, raw_token


async def resolve_session_token(
    session: AsyncSession,
    raw_token: str,
) -> tuple[User, UserSession] | None:
    now = datetime.now(UTC)
    token_hash = sha256_hex(raw_token)
    row = await session.execute(
        select(User, UserSession)
        .join(UserSession, UserSession.user_id == User.id)
        .where(
            UserSession.token_hash == token_hash,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > now,
        )
    )
    pair = row.first()
    if pair is None:
        return None
    user, usess = pair[0], pair[1]
    if user.status != "ACTIVE":
        return None
    if usess.last_used_at + timedelta(hours=SESSION_IDLE_HOURS) < now:
        usess.revoked_at = now
        await session.commit()
        return None
    usess.last_used_at = now
    await session.commit()
    return user, usess


async def resolve_pat_token(
    session: AsyncSession,
    raw_pat: str,
) -> tuple[User, ApiToken] | None:
    now = datetime.now(UTC)
    token_hash = sha256_hex(raw_pat)
    row = await session.execute(
        select(User, ApiToken)
        .join(ApiToken, ApiToken.user_id == User.id)
        .where(ApiToken.token_hash == token_hash, ApiToken.revoked_at.is_(None))
    )
    pair = row.first()
    if pair is None:
        return None
    user, pat = pair[0], pair[1]
    if user.status != "ACTIVE":
        return None
    if pat.expires_at is not None and pat.expires_at <= now:
        return None
    pat.last_used_at = now
    await session.commit()
    return user, pat


async def create_pat(
    session: AsyncSession,
    *,
    user: User,
    name: str,
    scopes: list[str],
    expires_days: int,
    actor_ip: str | None,
    request_id: str | None,
) -> tuple[ApiToken, str]:
    raw = f"aegis_pat_{secrets.token_urlsafe(28)}"
    pat = ApiToken(
        user_id=user.id,
        name=name,
        token_prefix=raw[:16],
        token_hash=sha256_hex(raw),
        scopes_json=scopes,
        expires_at=datetime.now(UTC) + timedelta(days=expires_days),
    )
    session.add(pat)
    await session.flush()
    await record_audit_event(
        session,
        org_id=user.org_id,
        actor_id=user.id,
        actor_ip=actor_ip,
        request_id=request_id,
        action="auth.pat_created",
        resource_type="api_token",
        resource_id=str(pat.id),
        after_json={"name": name, "scopes": scopes},
    )
    await session.commit()
    return pat, raw


async def revoke_all_user_credentials(session: AsyncSession, user_id: uuid.UUID) -> None:
    now = datetime.now(UTC)
    await session.execute(
        update(UserSession)
        .where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    await session.execute(
        update(ApiToken)
        .where(ApiToken.user_id == user_id, ApiToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )


async def issue_one_time_token(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    purpose: str,
    created_by: uuid.UUID | None,
    ttl_hours: int = 24,
) -> tuple[str, OneTimeToken]:
    raw = secrets.token_urlsafe(32)
    rec = OneTimeToken(
        user_id=user_id,
        purpose=purpose,
        token_hash=sha256_hex(raw),
        expires_at=datetime.now(UTC) + timedelta(hours=ttl_hours),
        created_by=created_by,
    )
    session.add(rec)
    await session.flush()
    return raw, rec


async def redeem_one_time_token(
    session: AsyncSession,
    *,
    raw_token: str,
    new_password: str,
    actor_ip: str | None,
    request_id: str | None,
) -> User:
    now = datetime.now(UTC)
    rec = await session.scalar(
        select(OneTimeToken).where(
            OneTimeToken.token_hash == sha256_hex(raw_token),
            OneTimeToken.used_at.is_(None),
            OneTimeToken.expires_at > now,
        )
    )
    if rec is None:
        raise AegisError(
            status=400,
            title="Invalid or expired token",
            detail="The setup or password reset token is invalid or has expired.",
            error_code="INVALID_ONE_TIME_TOKEN",
        )
    user = await session.scalar(select(User).where(User.id == rec.user_id))
    if user is None or user.status != "ACTIVE":
        raise AegisError(
            status=400,
            title="Account unavailable",
            detail="This account cannot be updated.",
            error_code="ACCOUNT_UNAVAILABLE",
        )
    validate_password_policy(new_password, email=user.email, display_name=user.display_name)
    user.password_hash = hash_password(new_password)
    user.failed_login_count = 0
    user.locked_until = None
    rec.used_at = now
    await revoke_all_user_credentials(session, user.id)
    await record_audit_event(
        session,
        org_id=user.org_id,
        actor_id=user.id,
        actor_ip=actor_ip,
        request_id=request_id,
        action=f"auth.token_redeemed.{rec.purpose}",
        resource_type="user",
        resource_id=str(user.id),
    )
    await session.commit()
    return user


def validate_timezone(tz: str) -> str:
    if tz not in available_timezones():
        raise AegisError(
            status=422,
            title="Invalid timezone",
            detail=f"Unknown IANA timezone: {tz}",
            error_code="INVALID_TIMEZONE",
        )
    return tz
