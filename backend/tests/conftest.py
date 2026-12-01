import pytest
from flask import g

from app import create_app, storage
from app.config import TestConfig
from app.extensions import db, limiter

PASSWORD = "coral1234"


@pytest.fixture
def app(monkeypatch):
    deleted = []
    monkeypatch.setattr(storage, "delete_user_objects", deleted.append)  # no MinIO in tests
    app = create_app(TestConfig)
    app.deleted_user_files = deleted

    # The fixture keeps one app context open for direct DB access; Flask then reuses it for
    # every request, so Flask-Login's cached user would leak between test clients. Forget it.
    @app.teardown_request
    def _forget_login_user(_exc):
        g.pop("_login_user", None)

    with app.app_context():
        db.create_all()
        limiter.reset()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


def register(client, email="eman@example.com", password=PASSWORD, **extra):
    body = {
        "full_name": "Eman Mansoor",
        "email": email,
        "organization": "Reef Lab",
        "password": password,
        "confirm_password": password,
        **extra,
    }
    return client.post("/api/auth/register", json=body)


def login(client, email="eman@example.com", password=PASSWORD):
    return client.post("/api/auth/login", json={"email": email, "password": password})


@pytest.fixture
def user_client(client):
    """A client with a registered, logged-in user."""
    assert register(client).status_code == 201
    assert login(client).status_code == 200
    return client
