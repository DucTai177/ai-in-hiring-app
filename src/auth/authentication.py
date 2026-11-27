"""Password hashing, authentication and user provisioning."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from collections import deque
from datetime import datetime, timezone

import bcrypt
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src import config
from src.database.models import Role, User, UserRole
from src.constants import ROLE_ADMIN, ROLE_HR, ROLE_HIRING, ROLE_AUDITOR


MIN_PASSWORD_LENGTH = 8
MAX_BCRYPT_BYTES = 72
_REVOKED_JTIS: deque[str] = deque(maxlen=4096)


class AuthenticationError(ValueError):
    pass


def hash_password(password: str) -> str:
    """Hash a password with bcrypt. Plain passwords are never stored or logged."""
    if not password or len(password) < MIN_PASSWORD_LENGTH:
        raise AuthenticationError(f"Mật khẩu phải có ít nhất {MIN_PASSWORD_LENGTH} ký tự.")
    password_bytes = password.encode("utf-8")
    if len(password_bytes) > MAX_BCRYPT_BYTES:
        raise AuthenticationError("Mật khẩu quá dài (tối đa 72 byte khi dùng bcrypt).")
    return bcrypt.hashpw(password_bytes, bcrypt.gensalt(rounds=12)).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    if not password or not password_hash:
        return False
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def authenticate(session: Session, username: str, password: str) -> User | None:
    """Return the active user matching ``username`` (or email) and password."""
    identifier = (username or "").strip().lower()
    if not identifier or not password:
        return None

    user = session.scalar(
        select(User).where(
            (func.lower(User.username) == identifier) | (func.lower(User.email) == identifier)
        )
    )
    if user is None or not user.is_active:
        return None
    if not verify_password(password, user.password_hash):
        return None
    return user


def get_user(session: Session, user_id: int) -> User | None:
    return session.get(User, user_id)


def _sign_token_payload(user_id: int, exp: int, jti: str, password_hash: str) -> str:
    message = f"{user_id}.{exp}.{jti}.{(password_hash or '')[:20]}".encode("utf-8")
    return hmac.new(config.get_session_secret(), message, hashlib.sha256).hexdigest()


def create_session_token(user: User, ttl_seconds: int | None = None) -> str:
    """Create an HMAC-SHA256 signed session token bound to user state."""
    ttl = config.SESSION_TTL_SECONDS if ttl_seconds is None else int(ttl_seconds)
    exp = int(time.time()) + ttl
    jti = secrets.token_hex(8)
    sig = _sign_token_payload(int(user.user_id), exp, jti, user.password_hash)
    return f"{int(user.user_id)}.{exp}.{jti}.{sig}"


def revoke_session_token(token: str | None) -> None:
    """Invalidate a session token immediately upon logout."""
    parts = (token or "").strip().split(".")
    if len(parts) == 4 and parts[2]:
        _REVOKED_JTIS.append(parts[2])


def verify_session_token(session: Session, token: str | None) -> User | None:
    """Verify signature, expiration, revocation, active flag, and password binding."""
    if not isinstance(token, str):
        return None
    parts = token.strip().split(".")
    if len(parts) != 4:
        return None
    try:
        user_id = int(parts[0])
        exp = int(parts[1])
    except ValueError:
        return None
    jti, sig = parts[2], parts[3]
    if not jti or jti in _REVOKED_JTIS or exp < int(time.time()):
        return None

    user = session.get(User, user_id)
    if user is None or not user.is_active:
        return None
    expected = _sign_token_payload(user_id, exp, jti, user.password_hash)
    if not hmac.compare_digest(sig, expected):
        return None
    return user


def create_user(
    session: Session,
    *,
    username: str,
    email: str,
    full_name: str,
    password: str,
    role_names: list[str] | tuple[str, ...],
    assigned_by: int | None = None,
    is_active: bool = True,
) -> User:
    username = (username or "").strip()
    email = (email or "").strip().lower()
    full_name = " ".join((full_name or "").split())

    if not username or len(username) > 100:
        raise AuthenticationError("Tên đăng nhập không hợp lệ.")
    if not email or "@" not in email:
        raise AuthenticationError("Email không hợp lệ.")
    if not full_name:
        raise AuthenticationError("Họ tên không được để trống.")
    if session.scalar(select(User).where(func.lower(User.username) == username.lower())):
        raise AuthenticationError("Tên đăng nhập đã tồn tại.")
    if session.scalar(select(User).where(func.lower(User.email) == email)):
        raise AuthenticationError("Email đã được sử dụng.")

    roles = list(session.scalars(select(Role).where(Role.role_name.in_(list(role_names)))))
    if not roles:
        raise AuthenticationError("Cần chọn ít nhất một vai trò hợp lệ.")

    user = User(
        username=username,
        email=email,
        full_name=full_name,
        password_hash=hash_password(password),
        is_active=is_active,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    session.add(user)
    session.flush()

    for role in roles:
        session.add(
            UserRole(
                user_id=user.user_id,
                role_id=role.role_id,
                assigned_by=assigned_by,
            )
        )
    session.flush()
    session.refresh(user)
    return user


def set_password(session: Session, user: User, new_password: str) -> None:
    user.password_hash = hash_password(new_password)
    user.updated_at = datetime.now(timezone.utc)
    session.flush()


def set_active(session: Session, user: User, active: bool) -> None:
    user.is_active = bool(active)
    user.updated_at = datetime.now(timezone.utc)
    session.flush()


def set_roles(
    session: Session,
    user: User,
    role_names: list[str] | tuple[str, ...],
    assigned_by: int | None = None,
) -> None:
    desired = set(role_names)
    roles = list(session.scalars(select(Role).where(Role.role_name.in_(desired))))
    if len(roles) != len(desired):
        raise AuthenticationError("Có vai trò không hợp lệ.")

    current = {role.role_name: role for role in user.roles}
    for role_name in desired - set(current):
        role = next(r for r in roles if r.role_name == role_name)
        session.add(UserRole(user_id=user.user_id, role_id=role.role_id, assigned_by=assigned_by))
    for role_name in set(current) - desired:
        link = session.get(UserRole, {"user_id": user.user_id, "role_id": current[role_name].role_id})
        if link:
            session.delete(link)
    session.flush()
    session.expire(user, ["roles"])
    session.refresh(user)


def role_names_for_user(user: User) -> list[str]:
    return sorted(role.role_name for role in user.roles)


DEMO_ROLES = (ROLE_HR, ROLE_HIRING, ROLE_ADMIN, ROLE_AUDITOR)
