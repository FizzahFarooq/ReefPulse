"""Module 1 tests: FR1-FR4 and SEC-1/3/5/6/8/10."""

from datetime import date, timedelta

import pytest
from conftest import PASSWORD, login, register

from app.extensions import db, mail
from app.models import (
    Analysis,
    AnalysisMode,
    AuditEvent,
    Location,
    PasswordResetToken,
    Report,
    User,
    utcnow,
)

# --- FR1: registration ------------------------------------------------------------------------


def test_register_creates_account_with_hashed_password(client):
    res = register(client, email="  Eman@Example.COM ")
    assert res.status_code == 201
    assert res.json["user"]["email"] == "eman@example.com"
    user = User.query.one()
    assert user.password_hash.startswith("$argon2id$")  # SEC-3: never stored readable
    assert PASSWORD not in user.password_hash
    assert "password" not in str(res.json)


def test_register_reports_each_invalid_field(client):
    res = client.post("/api/auth/register", json={"email": "not-an-email", "password": "short"})
    assert res.status_code == 400
    errors = res.json["errors"]
    assert set(errors) >= {"full_name", "email", "organization", "password", "confirm_password"}
    assert "valid email" in errors["email"][0]


@pytest.mark.parametrize("pw", ["abcdefgh", "12345678", "abc123"])
def test_register_password_policy(client, pw):
    res = register(client, password=pw)
    assert res.status_code == 400
    assert "at least 8 characters" in res.json["errors"]["password"][0]


def test_register_password_mismatch(client):
    res = register(client, confirm_password="different123")
    assert res.json["errors"]["confirm_password"] == ["Passwords do not match."]


def test_register_blank_fields_are_required(client):
    res = register(client, full_name="   ", organization="")
    assert res.json["errors"]["full_name"] == ["Full name is required."]
    assert res.json["errors"]["organization"] == ["Organization is required."]


def test_register_duplicate_email_case_insensitive(client):
    register(client)
    res = register(client, email="EMAN@example.com")
    assert res.status_code == 400
    assert "already exists" in res.json["errors"]["email"][0]


# --- FR2: login / access control ------------------------------------------------------------


def test_login_and_me(user_client):
    res = user_client.get("/api/auth/me")
    assert res.status_code == 200
    assert res.json["user"]["full_name"] == "Eman Mansoor"
    assert res.headers["Cache-Control"] == "no-store"


def test_login_error_does_not_reveal_which_field_was_wrong(client):
    register(client)
    wrong_pw = login(client, password="wrong1234")
    unknown = login(client, email="nobody@example.com")
    assert wrong_pw.status_code == unknown.status_code == 401
    assert wrong_pw.json == unknown.json == {"message": "Incorrect email or password."}


def test_login_validates_input(client):
    res = client.post("/api/auth/login", json={"email": "x"})
    assert res.status_code == 400
    assert set(res.json["errors"]) == {"email", "password"}


@pytest.mark.parametrize(
    ("method", "path"),
    [("get", "/api/auth/me"), ("get", "/api/profile"), ("patch", "/api/profile"),
     ("delete", "/api/profile")],
)  # fmt: skip
def test_protected_endpoints_need_session(client, method, path):  # SEC-1
    res = getattr(client, method)(path, json={})
    assert res.status_code == 401


def test_failed_logins_are_audited(client):  # SEC-10
    register(client)
    login(client, password="wrong1234")
    login(client, email="ghost@example.com")
    events = AuditEvent.query.filter_by(event="login_failed").all()
    assert {e.email for e in events} == {"eman@example.com", "ghost@example.com"}
    assert all(e.created_at for e in events)


def test_account_lockout_after_5_failed_guesses(client):  # SEC-6
    register(client)
    for _ in range(5):
        assert login(client, password="wrong1234").status_code == 401
    blocked = login(client)  # even the right password is refused now
    assert blocked.status_code == 429
    assert "Too many attempts" in blocked.json["message"]
    # the limit is per account: another account is unaffected
    register(client, email="fizzah@example.com")
    assert login(client, email="fizzah@example.com").status_code == 200


def test_successful_logins_do_not_count_towards_lockout(client):
    register(client)
    for _ in range(7):
        assert login(client).status_code == 200


def test_session_settings(app):  # SEC-5
    assert app.config["PERMANENT_SESSION_LIFETIME"] == timedelta(minutes=30)
    assert app.config["SESSION_REFRESH_EACH_REQUEST"] is True
    assert app.config["SESSION_COOKIE_HTTPONLY"] is True


# --- FR4.4: logout ----------------------------------------------------------------------------


def test_logout_kills_session_even_if_cookie_is_replayed(user_client):
    cookie = user_client.get_cookie("reefpulse_session")
    assert user_client.post("/api/auth/logout").status_code == 204
    assert user_client.get("/api/auth/me").status_code == 401
    user_client.set_cookie(cookie.key, cookie.value)  # attacker re-uses the old cookie
    assert user_client.get("/api/auth/me").status_code == 401


def test_login_issues_new_session_id(client):  # no session fixation
    register(client)
    client.get("/api/auth/me")
    before = client.get_cookie("reefpulse_session")
    login(client)
    after = client.get_cookie("reefpulse_session")
    assert after is not None and (before is None or before.value != after.value)


# --- FR3: password recovery -------------------------------------------------------------------


def request_reset(client, email="eman@example.com"):
    with mail.record_messages() as outbox:
        res = client.post("/api/auth/forgot-password", json={"email": email})
    return res, outbox


def reset(client, token, password):
    body = {"token": token, "password": password, "confirm_password": password}
    return client.post("/api/auth/reset-password", json=body)


def token_from(outbox):
    return outbox[0].body.split("token=")[1].split()[0]


def test_forgot_password_same_answer_for_unknown_email(client):
    register(client)
    known, outbox = request_reset(client)
    unknown, outbox2 = request_reset(client, "ghost@example.com")
    assert known.status_code == unknown.status_code == 202
    assert known.json == unknown.json
    assert len(outbox) == 1 and outbox2 == []
    assert "/reset-password?token=" in outbox[0].body


def test_reset_password_full_flow(client, app):
    register(client)
    other = app.test_client()  # a second, already logged-in browser
    assert login(other).status_code == 200

    _, outbox = request_reset(client)
    token = token_from(outbox)
    assert PasswordResetToken.query.one().token_hash != token  # only the hash is stored

    assert client.post("/api/auth/reset-password/check", json={"token": token}).json["valid"]
    res = reset(client, token, "newpass99")
    assert res.status_code == 200

    assert other.get("/api/auth/me").status_code == 401  # FR3.4: old sessions terminated
    assert login(client).status_code == 401  # old password no longer works
    assert login(client, password="newpass99").status_code == 200
    assert AuditEvent.query.filter_by(event="password_reset").count() == 1

    # FR3.2: single use
    again = reset(client, token, "other999")
    assert again.status_code == 400 and again.json["valid"] is False


def test_reset_link_expires_after_60_minutes(client):
    register(client)
    _, outbox = request_reset(client)
    token = token_from(outbox)
    row = PasswordResetToken.query.one()
    row.expires_at = utcnow() - timedelta(seconds=1)
    db.session.commit()
    res = reset(client, token, "newpass99")
    assert res.status_code == 400
    assert "expired" in res.json["message"]
    assert login(client).status_code == 200  # FR3.5: password unchanged


def test_new_reset_request_invalidates_older_link(client):
    register(client)
    first = token_from(request_reset(client)[1])
    request_reset(client)
    res = client.post("/api/auth/reset-password/check", json={"token": first})
    assert res.status_code == 400


def test_reset_enforces_password_policy(client):
    register(client)
    token = token_from(request_reset(client)[1])
    res = reset(client, token, "short")
    assert res.status_code == 400 and "password" in res.json["errors"]
    assert client.post("/api/auth/reset-password/check", json={"token": token}).json["valid"]


def test_invalid_token(client):
    res = client.post("/api/auth/reset-password/check", json={"token": "made-up"})
    assert res.status_code == 400


# --- FR4: profile ------------------------------------------------------------------------------


def test_profile_view_and_update(user_client):
    assert user_client.get("/api/profile").json["user"]["organization"] == "Reef Lab"
    body = {"full_name": " Eman M. ", "organization": "KAUST", "email": "hacker@example.com"}
    res = user_client.patch("/api/profile", json=body)
    assert res.status_code == 200
    user = res.json["user"]
    assert (user["full_name"], user["organization"]) == ("Eman M.", "KAUST")
    assert user["email"] == "eman@example.com"  # e-mail is read-only


def test_profile_update_requires_fields(user_client):
    res = user_client.patch("/api/profile", json={"full_name": "", "organization": " "})
    assert res.status_code == 400
    assert set(res.json["errors"]) == {"full_name", "organization"}


def test_delete_account_requires_correct_password(user_client):
    res = user_client.delete("/api/profile", json={"password": "wrong1234"})
    assert res.status_code == 400
    assert res.json["errors"]["password"] == ["Incorrect password."]
    assert User.query.count() == 1


def test_delete_account_removes_all_user_data(user_client, app):  # FR4.3, SEC-8
    user = User.query.one()
    loc = Location(user_id=user.id, name="Hurghada Reef", name_key=Location.key("Hurghada Reef"))
    db.session.add(loc)
    db.session.flush()
    analysis = Analysis(user_id=user.id, location_id=loc.id, mode=AnalysisMode.SINGLE)
    db.session.add(analysis)
    db.session.flush()
    db.session.add(Report(user_id=user.id, analysis_id=analysis.id, reference_number="RP-1",
                          share_token="x" * 43))  # fmt: skip
    db.session.commit()
    user_id = user.id

    assert user_client.delete("/api/profile", json={"password": PASSWORD}).status_code == 204
    db.session.expire_all()
    for model in (User, Location, Analysis, Report):
        assert model.query.count() == 0, model.__name__
    assert app.deleted_user_files == [user_id]  # stored files removed too
    assert AuditEvent.query.filter_by(event="account_deleted", user_id=user_id).count() == 1
    assert user_client.get("/api/auth/me").status_code == 401
    assert login(user_client).status_code == 401


def test_location_key_is_case_and_space_insensitive():  # FR5.5 (used from Phase 2)
    assert Location.key("  Hurghada   Reef ") == Location.key("hurghada reef")


def test_schema_accepts_analysis_dates(user_client):
    """Smoke test that the image/ARHS tables accept typical values."""
    from app.models import ArhsRecord, HealthCategory, Image, ImageRole

    user = User.query.one()
    loc = Location(user_id=user.id, name="Reef A", name_key="reef a")
    db.session.add(loc)
    db.session.flush()
    a = Analysis(user_id=user.id, location_id=loc.id, mode=AnalysisMode.SINGLE)
    db.session.add(a)
    db.session.flush()
    db.session.add_all([
        Image(analysis_id=a.id, role=ImageRole.SINGLE, original_filename="r.jpg",
              content_type="image/jpeg", size_bytes=10, width=1024, height=768,
              capture_date=date(2026, 1, 1), depth_m=4.5, original_key="users/1/x.jpg",
              coverage={"live_coral": 40.0}),
        ArhsRecord(analysis_id=a.id, user_id=user.id, location_id=loc.id, score=72.5,
                   category=HealthCategory.HEALTHY, formula=AnalysisMode.SINGLE,
                   components={"live": 0.4}, observed_at=date(2026, 1, 1)),
    ])  # fmt: skip
    db.session.commit()
    assert a.arhs.category == HealthCategory.HEALTHY
    assert a.images[0].coverage["live_coral"] == 40.0
