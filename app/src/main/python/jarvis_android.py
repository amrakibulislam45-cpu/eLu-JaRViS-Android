"""In-process eLu JaRViS backend bootstrap for the Android APK."""
from __future__ import annotations
import os
import threading
from pathlib import Path

_server = None
_server_thread = None
_server_lock = threading.Lock()


def start_server(home_dir: str, data_dir: str, frontend_dir: str, shared_storage: str):
    global _server, _server_thread
    with _server_lock:
        if _server_thread and _server_thread.is_alive():
            return "already-running"
        home = Path(home_dir)
        data = Path(data_dir)
        frontend = Path(frontend_dir)
        for p in (home, data, frontend, data / "uploads", data / "generated", data / "workspace", data / "logs"):
            p.mkdir(parents=True, exist_ok=True)
        os.environ["JARVIS_HOME"] = str(home)
        os.environ["JARVIS_ENV_FILE"] = str(home / ".env")
        os.environ["JARVIS_DATA_DIR"] = str(data)
        os.environ["JARVIS_FRONTEND_DIR"] = str(frontend)
        os.environ["JARVIS_FILES_ROOT"] = str(shared_storage)
        os.environ["JARVIS_HOST"] = "127.0.0.1"
        os.environ["JARVIS_PORT"] = "8765"
        os.environ["JARVIS_EMBEDDED_ANDROID"] = "1"

        # Migrate any legacy plaintext credentials before importing provider modules.
        from backend.services import secret_store
        if not secret_store.available():
            raise RuntimeError("Android Keystore vault did not initialize; refusing to start with plaintext credential storage")
        migration = secret_store.migrate_legacy_env_file(home / ".env")
        if not secret_store.bootstrap():
            raise RuntimeError("Could not load Android Keystore credentials")

        from werkzeug.serving import make_server
        from backend.app import create_app, setup_logging
        from backend import config

        # Re-read the app-local .env after the Android paths have been configured.
        config.BASE_DIR = home
        config.ENV_FILE = home / ".env"
        config.DATA_DIR = data
        config.DB_PATH = data / "jarvis.db"
        config.UPLOAD_DIR = data / "uploads"
        config.GENERATED_DIR = data / "generated"
        config.WORKSPACE_DIR = data / "workspace"
        config.LOG_DIR = data / "logs"
        config.FRONTEND_DIR = frontend
        config.FILES_ROOT = Path(shared_storage)
        for p in (config.DATA_DIR, config.UPLOAD_DIR, config.GENERATED_DIR, config.WORKSPACE_DIR, config.LOG_DIR):
            p.mkdir(parents=True, exist_ok=True)
        setup_logging()
        if migration.get("migrated"):
            import logging
            logging.getLogger("jarvis").info("Migrated %s secret values into Android Keystore vault", migration["migrated"])
        app = create_app(start_scheduler=True)
        _server = make_server("127.0.0.1", 8765, app, threaded=True)
        _server_thread = threading.Thread(target=_server.serve_forever, name="elu-jarvis-http", daemon=True)
        _server_thread.start()
        return "started"


def stop_server():
    global _server, _server_thread
    with _server_lock:
        if _server is not None:
            try:
                _server.shutdown()
            except Exception:
                pass
        _server = None
        _server_thread = None
        return "stopped"
