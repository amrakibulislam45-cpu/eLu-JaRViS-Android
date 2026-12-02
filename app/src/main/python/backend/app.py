"""
eLu JaRViS - main server.

Run:  python -m backend.app     (start.sh does this for you)
Then open http://127.0.0.1:8765 in Chrome on the same phone.
"""
import logging
import os
import secrets
from datetime import timedelta
from logging.handlers import RotatingFileHandler

from flask import Flask, jsonify, send_from_directory

from . import config
from . import database as db
from .routes.api import bp as api_bp
from .services import scheduler, secret_store


def setup_logging():
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    root = logging.getLogger()
    root.setLevel(logging.DEBUG if config.DEBUG else logging.INFO)
    fh = RotatingFileHandler(config.LOG_DIR / "jarvis.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    fh.setFormatter(fmt)
    sh = logging.StreamHandler()
    sh.setFormatter(fmt)
    root.handlers = [fh, sh]
    logging.getLogger("werkzeug").setLevel(logging.WARNING)


def create_app(start_scheduler: bool = True) -> Flask:
    app = Flask(__name__, static_folder=None)
    secret = config.SECRET_KEY
    if secret == "change-me-run-install-sh":
        # Prefer the Android Keystore vault on-device; keep the DB fallback for desktop tests.
        stored_secret = secret_store.get("JARVIS_SECRET_KEY", "") if secret_store.available() else ""
        secret = stored_secret if stored_secret and stored_secret != "change-me-run-install-sh" else (db.get_setting("_secret") or secrets.token_hex(32))
        if secret_store.available():
            secret_store.set("JARVIS_SECRET_KEY", secret)
        else:
            db.set_setting("_secret", secret)
    app.config.update(
        SECRET_KEY=secret,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        PERMANENT_SESSION_LIFETIME=timedelta(days=30),
        MAX_CONTENT_LENGTH=200 * 1024 * 1024,  # 200 MB uploads (videos)
        JSON_AS_ASCII=False,
    )
    app.json.ensure_ascii = False
    app.register_blueprint(api_bp)
    db.get_conn()

    @app.after_request
    def security_headers(resp):
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "SAMEORIGIN"
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["Permissions-Policy"] = "camera=(self), microphone=(self), geolocation=(self)"
        return resp

    @app.get("/")
    def index():
        return send_from_directory(config.FRONTEND_DIR, "index.html")

    @app.get("/<path:path>")
    def static_files(path):
        full = config.FRONTEND_DIR / path
        if full.is_file():
            resp = send_from_directory(config.FRONTEND_DIR, path)
            if path == "sw.js":
                resp.headers["Service-Worker-Allowed"] = "/"
                resp.headers["Cache-Control"] = "no-cache"
            return resp
        if path.startswith("api/"):
            return jsonify({"ok": False, "error": "not found"}), 404
        return send_from_directory(config.FRONTEND_DIR, "index.html")

    if start_scheduler and os.environ.get("JARVIS_NO_SCHEDULER") != "1":
        scheduler.start()
    return app


def main():
    setup_logging()
    app = create_app()
    log = logging.getLogger("jarvis")
    log.info("%s v%s running at http://%s:%s", config.APP_NAME, config.APP_VERSION, config.HOST, config.PORT)
    try:
        from waitress import serve  # production server (pure Python)
        serve(app, host=config.HOST, port=config.PORT, threads=8)
    except ImportError:
        app.run(host=config.HOST, port=config.PORT, debug=False, threaded=True)


if __name__ == "__main__":
    main()
