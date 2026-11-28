"""Health check: confirms the API can reach every infrastructure service."""

from flask import Blueprint, current_app
from minio import Minio
from redis import Redis
from sqlalchemy import text

from .extensions import db

bp = Blueprint("health", __name__, url_prefix="/api")


def _check(fn):
    try:
        fn()
        return "ok"
    except Exception as exc:  # noqa: BLE001 - report any failure as a status string
        return f"error: {exc.__class__.__name__}"


def _minio():
    cfg = current_app.config
    client = Minio(
        cfg["MINIO_ENDPOINT"],
        access_key=cfg["MINIO_ACCESS_KEY"],
        secret_key=cfg["MINIO_SECRET_KEY"],
        secure=cfg["MINIO_SECURE"],
    )
    client.bucket_exists(cfg["MINIO_BUCKET"])


@bp.get("/health")
def health():
    services = {
        "database": _check(lambda: db.session.execute(text("SELECT 1"))),
        "redis": _check(lambda: Redis.from_url(current_app.config["REDIS_URL"]).ping()),
        "storage": _check(_minio),
    }
    healthy = all(v == "ok" for v in services.values())
    body = {"status": "ok" if healthy else "degraded", "services": services}
    return body, 200 if healthy else 503
