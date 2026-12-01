"""Module 1 - authentication and account management (FR1-FR4, SEC-3/5/6/8/10).

POST   /api/auth/register                 FR1.1-1.3
POST   /api/auth/login                    FR2.1-2.3 (5 failed guesses / account / 15 min - SEC-6)
POST   /api/auth/logout                   FR4.4
GET    /api/auth/me                       current user, 401 if not logged in
POST   /api/auth/forgot-password          FR3.1 (same answer whether or not the e-mail exists)
POST   /api/auth/reset-password/check     FR3.5 (lets the page show "link expired" up front)
POST   /api/auth/reset-password           FR3.2-3.4
GET    /api/profile                       FR4.1
PATCH  /api/profile                       FR4.2
DELETE /api/profile                       FR4.3 (password re-entry)
"""

import logging

from flask import Blueprint, current_app, request, session
from flask_login import current_user, login_required, login_user, logout_user
from marshmallow import ValidationError
from sqlalchemy.exc import IntegrityError

from .. import storage
from ..extensions import db, limiter, login_manager
from ..models import User, utcnow
from . import schemas
from .security import (
    audit,
    create_reset_token,
    find_valid_token,
    hash_password,
    send_reset_email,
    verify_password,
)

log = logging.getLogger(__name__)
bp = Blueprint("auth", __name__, url_prefix="/api")

LOGIN_FAILED = "Incorrect email or password."  # never says which one was wrong (FR2.2)
RESET_SENT = "If an account exists for this email, a reset link has been sent."  # FR3.1
LINK_INVALID = "This reset link is invalid, has expired or was already used. Request a new one."


# --- helpers -----------------------------------------------------------------------------------


def load(schema_cls):
    """Validate the JSON body; raises ValidationError (turned into a 400 below)."""
    return schema_cls().load(request.get_json(silent=True) or {})


def field_error(field: str, message: str) -> ValidationError:
    return ValidationError({field: [message]})


@bp.errorhandler(ValidationError)
def validation_error(err: ValidationError):
    return {"message": "Please correct the highlighted fields.", "errors": err.messages}, 400


@login_manager.user_loader
def load_user(session_id: str) -> User | None:
    """Session holds "<user id>.<session version>"; a version bump (password reset) or a
    deleted account makes every existing session invalid."""
    user_id, _, version = session_id.partition(".")
    if not user_id.isdigit() or not version.isdigit():
        return None
    user = db.session.get(User, int(user_id))
    return user if user and user.session_version == int(version) else None


@login_manager.unauthorized_handler
def unauthorized():
    return {"message": "Please log in to continue."}, 401


def _login_email_key() -> str:
    data = request.get_json(silent=True) or {}
    email = data.get("email") if isinstance(data, dict) else None
    return f"login:{str(email or '').strip().casefold()}"


def _start_session(user: User) -> None:
    session.clear()
    current_app.session_interface.regenerate(session)  # new session id: no session fixation
    login_user(user)


# --- registration / login / logout ----------------------------------------------------------


@bp.post("/auth/register")
@limiter.limit("10 per hour")
def register():
    data = load(schemas.RegisterSchema)
    email = data["email"].casefold()
    if User.query.filter_by(email=email).first():
        raise field_error("email", "An account with this email already exists.")
    user = User(
        full_name=data["full_name"],
        email=email,
        organization=data["organization"],
        password_hash=hash_password(data["password"]),
    )
    db.session.add(user)
    try:
        db.session.commit()
    except IntegrityError:  # two simultaneous registrations with the same e-mail
        db.session.rollback()
        raise field_error("email", "An account with this email already exists.") from None
    return {"message": "Account created. You can now log in.", "user": user.to_dict()}, 201


@bp.post("/auth/login")
@limiter.limit("30 per minute")  # per IP, against spraying many accounts
@limiter.limit(
    lambda: current_app.config["LOGIN_FAILURES_PER_ACCOUNT"],
    key_func=_login_email_key,
    deduct_when=lambda response: response.status_code == 401,  # only failures count (SEC-6)
)
def login():
    data = load(schemas.LoginSchema)
    email = data["email"].casefold()
    user = User.query.filter_by(email=email).first()
    if not verify_password(user, data["password"]):
        audit("login_failed", user, email=email)
        db.session.commit()
        return {"message": LOGIN_FAILED}, 401
    db.session.commit()  # saves a re-hashed password if argon2 parameters changed
    _start_session(user)
    return {"user": user.to_dict()}


@bp.post("/auth/logout")
def logout():
    logout_user()
    session.clear()  # Flask-Session deletes it from Redis: the old cookie is dead (SEC-5)
    return "", 204


@bp.get("/auth/me")
@login_required
def me():
    return {"user": current_user.to_dict()}


# --- password recovery ----------------------------------------------------------------------


@bp.post("/auth/forgot-password")
@limiter.limit("5 per 15 minutes")  # per IP
@limiter.limit("3 per 15 minutes", key_func=lambda: "reset:" + _login_email_key())
def forgot_password():
    data = load(schemas.ForgotPasswordSchema)
    user = User.query.filter_by(email=data["email"].casefold()).first()
    if user:
        token = create_reset_token(user)
        audit("password_reset_requested", user)
        db.session.commit()
        try:
            send_reset_email(user, token)
        except Exception:  # noqa: BLE001 - never reveal mail problems (or account existence)
            log.exception("could not send password reset e-mail")
    return {"message": RESET_SENT}, 202


@bp.post("/auth/reset-password/check")
@limiter.limit("30 per minute")
def check_reset_token():
    data = load(schemas.TokenSchema)
    if not find_valid_token(data["token"]):
        return {"message": LINK_INVALID, "valid": False}, 400
    return {"valid": True}


@bp.post("/auth/reset-password")
@limiter.limit("10 per 15 minutes")
def reset_password():
    data = load(schemas.ResetPasswordSchema)
    row = find_valid_token(data["token"])
    if row is None:
        return {"message": LINK_INVALID, "valid": False}, 400
    user = row.user
    user.password_hash = hash_password(data["password"])
    user.session_version += 1  # logs out every existing session (FR3.4)
    row.used_at = utcnow()
    audit("password_reset", user)
    db.session.commit()
    if current_user.is_authenticated:
        logout_user()
        session.clear()
    return {"message": "Your password has been reset. Please log in with your new password."}


# --- profile ---------------------------------------------------------------------------------


@bp.get("/profile")
@login_required
def get_profile():
    return {"user": current_user.to_dict()}


@bp.patch("/profile")
@login_required
def update_profile():
    data = load(schemas.ProfileUpdateSchema)  # e-mail is the login id and cannot change
    current_user.full_name = data["full_name"]
    current_user.organization = data["organization"]
    db.session.commit()
    return {"message": "Your changes have been saved.", "user": current_user.to_dict()}


@bp.delete("/profile")
@login_required
@limiter.limit("5 per 15 minutes")
def delete_account():
    data = load(schemas.DeleteAccountSchema)
    user = db.session.get(User, current_user.id)
    if not verify_password(user, data["password"]):
        raise field_error("password", "Incorrect password.")
    user_id = user.id
    audit("account_deleted", user)
    db.session.delete(user)  # ON DELETE CASCADE removes all rows, incl. report share links
    db.session.commit()
    logout_user()
    session.clear()
    try:
        storage.delete_user_objects(user_id)
    except Exception:  # noqa: BLE001 - DB data is already gone; files are retried by cleanup
        log.exception("could not delete stored files of deleted user %s", user_id)
    return "", 204
