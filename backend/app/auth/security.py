"""Password hashing, reset tokens, audit logging and the reset e-mail."""

import hashlib
import secrets
from datetime import UTC, datetime

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from flask import current_app, has_request_context, request
from flask_mail import Message

from ..extensions import db, mail
from ..models import AuditEvent, PasswordResetToken, User, utcnow

_hasher = PasswordHasher()  # argon2id with library defaults (SEC-3)
# Verified when the e-mail is unknown, so a failed login takes the same time either way
# and response timing does not reveal which e-mails are registered.
_DUMMY_HASH = _hasher.hash("not-a-real-password-0")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(user: User | None, password: str) -> bool:
    try:
        _hasher.verify(user.password_hash if user else _DUMMY_HASH, password)
    except (VerificationError, InvalidHashError):
        return False
    if user is None:
        return False
    if _hasher.check_needs_rehash(user.password_hash):  # argon2 parameters were raised
        user.password_hash = hash_password(password)
    return True


def audit(event: str, user: User | None = None, email: str | None = None, **detail) -> None:
    """Record a security event (SEC-10). Caller commits."""
    db.session.add(
        AuditEvent(
            event=event,
            user_id=user.id if user else None,
            email=user.email if user else email,
            ip=request.remote_addr if has_request_context() else None,
            detail=detail or None,
        )
    )


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_reset_token(user: User) -> str:
    """New single-use token; any older unused tokens of the user stop working. Caller commits."""
    now = utcnow()
    PasswordResetToken.query.filter_by(user_id=user.id, used_at=None).update({"used_at": now})
    token = secrets.token_urlsafe(32)
    db.session.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=_token_hash(token),
            expires_at=now + current_app.config["PASSWORD_RESET_TTL"],
        )
    )
    return token


def find_valid_token(token: str) -> PasswordResetToken | None:
    row = PasswordResetToken.query.filter_by(token_hash=_token_hash(token)).first()
    if row is None or row.used_at is not None:
        return None
    expires = row.expires_at
    if expires.tzinfo is None:  # SQLite returns naive datetimes
        expires = expires.replace(tzinfo=UTC)
    return row if expires > datetime.now(UTC) else None


def send_reset_email(user: User, token: str) -> None:
    link = f"{current_app.config['FRONTEND_ORIGIN']}/reset-password?token={token}"
    minutes = int(current_app.config["PASSWORD_RESET_TTL"].total_seconds() // 60)
    msg = Message(
        subject="Reset your ReefPulse password",
        recipients=[user.email],
        body=(
            f"Hello {user.full_name},\n\n"
            f"We received a request to reset your ReefPulse password. Open this link to choose a "
            f"new one:\n\n{link}\n\n"
            f"The link works once and expires in {minutes} minutes. If you did not ask for a "
            f"reset, you can ignore this e-mail - your password stays the same.\n\n"
            f"ReefPulse"
        ),
    )
    mail.send(msg)
