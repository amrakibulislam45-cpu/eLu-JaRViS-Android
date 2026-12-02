"""
eLu JaRViS - Configuration loader.

Reads settings from the `.env` file in the project root (no extra library needed).
API keys are NEVER hard-coded here. Put them in `.env` (see `.env.example`).
"""
import os
from pathlib import Path

BASE_DIR = Path(os.environ.get("JARVIS_HOME", Path(__file__).resolve().parent.parent)).resolve()
ENV_FILE = Path(os.environ.get("JARVIS_ENV_FILE", str(BASE_DIR / ".env"))).resolve()
APP_NAME = "eLu JaRViS"
APP_VERSION = "2.0.1-standalone"


def _load_env_file(path: Path) -> None:
    """Very small .env parser: KEY=VALUE lines, '#' comments, optional quotes."""
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        # Real environment variables win over the file
        os.environ.setdefault(key, value)


_load_env_file(ENV_FILE)


def env(key: str, default: str = "") -> str:
    return os.environ.get(key, default).strip()


def env_bool(key: str, default: bool = False) -> bool:
    v = env(key, "1" if default else "0").lower()
    return v in ("1", "true", "yes", "on")


def env_int(key: str, default: int) -> int:
    try:
        return int(env(key, str(default)))
    except ValueError:
        return default


# ---------- Paths ----------
DATA_DIR = Path(env("JARVIS_DATA_DIR", str(BASE_DIR / "data")))
DB_PATH = DATA_DIR / "jarvis.db"
UPLOAD_DIR = DATA_DIR / "uploads"
GENERATED_DIR = DATA_DIR / "generated"
WORKSPACE_DIR = DATA_DIR / "workspace"      # coding assistant projects
LOG_DIR = DATA_DIR / "logs"
FRONTEND_DIR = Path(env("JARVIS_FRONTEND_DIR", str(BASE_DIR / "frontend"))).resolve()

# Folder that the File Manager is allowed to browse.
# On Android, shared phone storage is the public external-storage root.
_default_files_root = Path.home() / "storage" / "shared"
FILES_ROOT = Path(env("JARVIS_FILES_ROOT", str(_default_files_root if _default_files_root.exists() else DATA_DIR)))

for _d in (DATA_DIR, UPLOAD_DIR, GENERATED_DIR, WORKSPACE_DIR, LOG_DIR):
    _d.mkdir(parents=True, exist_ok=True)

# ---------- Server ----------
HOST = env("JARVIS_HOST", "127.0.0.1")
PORT = env_int("JARVIS_PORT", 8765)
DEBUG = env_bool("JARVIS_DEBUG", False)

# ---------- AI providers (all optional; at least one recommended) ----------
AI_PROVIDER = env("AI_PROVIDER", "auto")  # auto | gemini | groq | openrouter | openai | ollama
GEMINI_API_KEY = env("GEMINI_API_KEY")
GEMINI_MODEL = env("GEMINI_MODEL", "gemini-2.5-flash")
GROQ_API_KEY = env("GROQ_API_KEY")
GROQ_MODEL = env("GROQ_MODEL", "llama-3.3-70b-versatile")
GROQ_VISION_MODEL = env("GROQ_VISION_MODEL", "meta-llama/llama-4-scout-17b-16e-instruct")
GROQ_WHISPER_MODEL = env("GROQ_WHISPER_MODEL", "whisper-large-v3")
OPENROUTER_API_KEY = env("OPENROUTER_API_KEY")
OPENROUTER_MODEL = env("OPENROUTER_MODEL", "auto")  # auto = pick a working free model
OPENAI_API_KEY = env("OPENAI_API_KEY")
OPENAI_BASE_URL = env("OPENAI_BASE_URL", "https://api.openai.com/v1")
OPENAI_MODEL = env("OPENAI_MODEL", "gpt-4o-mini")
OLLAMA_URL = env("OLLAMA_URL", "http://127.0.0.1:11434")
OLLAMA_MODEL = env("OLLAMA_MODEL", "qwen2.5:1.5b")

# ---------- Other optional services ----------
EMAIL_ADDRESS = env("EMAIL_ADDRESS")
EMAIL_APP_PASSWORD = env("EMAIL_APP_PASSWORD")
EMAIL_SMTP_HOST = env("EMAIL_SMTP_HOST", "smtp.gmail.com")
EMAIL_SMTP_PORT = env_int("EMAIL_SMTP_PORT", 465)
EMAIL_IMAP_HOST = env("EMAIL_IMAP_HOST", "imap.gmail.com")
HOME_ASSISTANT_URL = env("HOME_ASSISTANT_URL")
HOME_ASSISTANT_TOKEN = env("HOME_ASSISTANT_TOKEN")
VIRUSTOTAL_API_KEY = env("VIRUSTOTAL_API_KEY")
DEFAULT_CITY = env("DEFAULT_CITY", "Dhaka")

# Secret used to sign login sessions. Generated automatically by install.sh.
SECRET_KEY = env("JARVIS_SECRET_KEY") or "change-me-run-install-sh"
