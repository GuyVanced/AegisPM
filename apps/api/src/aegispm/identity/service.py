"""Identity service: Argon2id password hashing and idempotent org/admin bootstrap."""

from __future__ import annotations

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from aegispm.identity.models import Organization, User, UserIdentity
from aegispm.identity.schemas import BootstrapResult

# OWASP recommended Argon2id baseline: m=19456 KiB, t=2, p=1
_PASSWORD_HASHER = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)


def hash_password(plaintext: str) -> str:
    return _PASSWORD_HASHER.hash(plaintext)


def verify_password(password_hash: str, plaintext: str) -> bool:
    try:
        return _PASSWORD_HASHER.verify(password_hash, plaintext)
    except VerifyMismatchError:
        return False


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
        org = Organization(name=org_name, slug=org_slug, default_timezone=timezone)
        session.add(org)
        await session.flush()
        created_org = True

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
    import uuid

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
