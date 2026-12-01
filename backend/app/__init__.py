from cachelib import SimpleCache
from flask import Flask, request
from redis import Redis
from werkzeug.exceptions import HTTPException

from .config import Config
from .extensions import cors, db, limiter, login_manager, mail, migrate, server_session


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    if not app.config.get("SECRET_KEY"):
        raise RuntimeError("SECRET_KEY is not set. Copy backend/.env.example to backend/.env.")

    if app.config["SESSION_TYPE"] == "redis":
        app.config.setdefault("SESSION_REDIS", Redis.from_url(app.config["REDIS_URL"]))
    else:
        app.config.setdefault("SESSION_CACHELIB", SimpleCache())

    db.init_app(app)
    migrate.init_app(app, db)
    server_session.init_app(app)
    login_manager.init_app(app)
    limiter.init_app(app)
    mail.init_app(app)
    cors.init_app(
        app,
        resources={r"/api/*": {"origins": app.config["FRONTEND_ORIGIN"]}},
        supports_credentials=True,
    )

    from . import models  # noqa: F401 - registers tables for Flask-Migrate
    from .analyses import bp as analyses_bp
    from .auth import bp as auth_bp
    from .health import bp as health_bp

    app.register_blueprint(health_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(analyses_bp)

    @app.after_request
    def no_store(response):
        # API answers hold private data: never cache them, so the browser back button cannot
        # show a protected page after logout (FR4.4).
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.errorhandler(HTTPException)
    def json_errors(err: HTTPException):
        messages = {
            404: "Not found.",
            405: "Method not allowed.",
            413: "The upload is too large.",
            429: "Too many attempts. Please wait a few minutes and try again.",
        }
        return {"message": messages.get(err.code, err.description)}, err.code

    return app
