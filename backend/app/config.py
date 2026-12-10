import os
from datetime import timedelta

from dotenv import load_dotenv

load_dotenv()


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY")

    SQLALCHEMY_DATABASE_URI = os.getenv("DATABASE_URL")
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    RQ_QUEUE = os.getenv("RQ_QUEUE", "analysis")

    # --- Sessions (SEC-5): server-side in Redis, 30 min idle timeout ---
    # The expiry is refreshed on every request, so it only runs out after 30 min of inactivity.
    # Logout deletes the session from Redis, so the old cookie stops working immediately.
    SESSION_TYPE = "redis"
    SESSION_PERMANENT = True
    SESSION_REFRESH_EACH_REQUEST = True
    SESSION_KEY_PREFIX = "session:"
    PERMANENT_SESSION_LIFETIME = timedelta(minutes=30)
    SESSION_COOKIE_NAME = "reefpulse_session"
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"  # cookie is not sent on cross-site POSTs (CSRF protection)
    SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true"

    # --- Rate limiting (SEC-6) ---
    RATELIMIT_STORAGE_URI = os.getenv("RATELIMIT_STORAGE_URI", REDIS_URL)
    RATELIMIT_HEADERS_ENABLED = True
    LOGIN_FAILURES_PER_ACCOUNT = "5 per 15 minutes"

    MINIO_ENDPOINT = os.getenv("MINIO_ENDPOINT", "localhost:9000")
    MINIO_ACCESS_KEY = os.getenv("MINIO_ACCESS_KEY")
    MINIO_SECRET_KEY = os.getenv("MINIO_SECRET_KEY")
    MINIO_BUCKET = os.getenv("MINIO_BUCKET", "reefpulse")
    MINIO_SECURE = os.getenv("MINIO_SECURE", "false").lower() == "true"

    MAIL_SERVER = os.getenv("MAIL_SERVER", "localhost")
    MAIL_PORT = int(os.getenv("MAIL_PORT", "1025"))
    MAIL_DEFAULT_SENDER = os.getenv("MAIL_DEFAULT_SENDER", "no-reply@reefpulse.local")

    FRONTEND_ORIGIN = os.getenv("FRONTEND_ORIGIN", "http://localhost:5173")
    PASSWORD_RESET_TTL = timedelta(minutes=60)  # FR3.2

    MAX_CONTENT_LENGTH = 45 * 1024 * 1024  # two 20 MB images + form data (FR5.4)

    # --- Analysis jobs ---
    JOB_TIMEOUT_S = 300  # REL-7: a job running longer than 5 min is stopped and marked Failed
    QUEUED_TIMEOUT_S = 1800  # a job waiting this long in the queue is assumed lost
    # "stub" = colour-rule placeholder until the trained model is available (Phase 3)
    SEGMENTER = os.getenv("SEGMENTER", "stub")
    MODEL_PATH = os.getenv("MODEL_PATH")  # trained checkpoint (best.pt) when SEGMENTER=model
    # test-split metrics shown on M8 (FR8.3); written by ml/scripts/evaluate.py next to best.pt
    MODEL_METRICS_PATH = os.getenv("MODEL_METRICS_PATH")
    PROCESSING_LONG_SIDE = 1024  # images are processed at the resolution used in training


class TestConfig(Config):
    TESTING = True
    SECRET_KEY = "test"
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SESSION_TYPE = "cachelib"  # in-memory sessions, no Redis needed for tests
    RATELIMIT_STORAGE_URI = "memory://"
    MAIL_SUPPRESS_SEND = True
    SEGMENTER = "stub"  # never load the trained model in tests, whatever backend/.env says
    MODEL_PATH = None
