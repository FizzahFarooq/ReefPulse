"""Input validation for the auth and profile forms (FR1.2, FR2.1, FR3.3, FR4.2).

Error messages are written for display beside each field (UI-14).
"""

import re

from marshmallow import (
    EXCLUDE,
    Schema,
    ValidationError,
    fields,
    pre_load,
    validate,
    validates_schema,
)

PASSWORD_RULE = "Password must be at least 8 characters and contain letters and numbers."


def password_policy(value: str) -> None:
    if len(value) < 8 or not re.search(r"[A-Za-z]", value) or not re.search(r"\d", value):
        raise ValidationError(PASSWORD_RULE)
    if len(value) > 128:
        raise ValidationError("Password must be at most 128 characters.")


def required_text(label: str, max_len: int) -> fields.String:
    return fields.String(
        required=True,
        validate=[
            validate.Length(min=1, error=f"{label} is required."),
            validate.Length(max=max_len, error=f"{label} must be at most {max_len} characters."),
        ],
        error_messages={"required": f"{label} is required.", "null": f"{label} is required."},
    )


def email_field() -> fields.Email:
    return fields.Email(
        required=True,
        validate=validate.Length(max=254, error="Email is too long."),
        error_messages={
            "required": "Email is required.",
            "null": "Email is required.",
            "invalid": "Enter a valid email address, e.g. name@example.com.",
        },
    )


def password_field(policy: bool = True) -> fields.String:
    check = password_policy if policy else validate.Length(min=1, error="Password is required.")
    return fields.String(
        required=True,
        validate=check,
        error_messages={"required": "Password is required.", "null": "Password is required."},
    )


class BaseSchema(Schema):
    class Meta:
        unknown = EXCLUDE

    @pre_load
    def strip_strings(self, data, **_kwargs):
        if not isinstance(data, dict):
            return data
        return {
            k: v.strip() if isinstance(v, str) and "password" not in k else v
            for k, v in data.items()
        }


class PasswordConfirmMixin:
    @validates_schema
    def passwords_match(self, data, **_kwargs):
        if "password" in data and data.get("password") != data.get("confirm_password"):
            raise ValidationError("Passwords do not match.", "confirm_password")


class RegisterSchema(PasswordConfirmMixin, BaseSchema):
    full_name = required_text("Full name", 120)
    email = email_field()
    organization = required_text("Organization", 160)
    password = password_field()
    confirm_password = fields.String(
        required=True, error_messages={"required": "Please confirm your password."}
    )


class LoginSchema(BaseSchema):
    email = email_field()
    password = password_field(policy=False)


class ForgotPasswordSchema(BaseSchema):
    email = email_field()


class TokenSchema(BaseSchema):
    token = fields.String(required=True, validate=validate.Length(min=1, max=200))


class ResetPasswordSchema(PasswordConfirmMixin, TokenSchema):
    password = password_field()
    confirm_password = fields.String(
        required=True, error_messages={"required": "Please confirm your password."}
    )


class ProfileUpdateSchema(BaseSchema):
    full_name = required_text("Full name", 120)
    organization = required_text("Organization", 160)


class DeleteAccountSchema(BaseSchema):
    password = password_field(policy=False)
