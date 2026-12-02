"""Isolated test environment: temp data dir, no scheduler, no real AI keys."""
import os
import tempfile

TMP = tempfile.mkdtemp(prefix="jarvis_test_")
os.environ["JARVIS_DATA_DIR"] = TMP
os.environ["JARVIS_FILES_ROOT"] = os.path.join(TMP, "storage")
os.environ["JARVIS_NO_SCHEDULER"] = "1"
os.environ["JARVIS_ENV_FILE"] = os.path.join(TMP, ".env")   # tests must never write into the source tree
for k in ("GEMINI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY", "OPENAI_API_KEY"):
    os.environ[k] = ""
os.environ["OLLAMA_ENABLED"] = "0"
# The web UI lives in app/src/main/assets/frontend in the Android project layout
os.environ["JARVIS_FRONTEND_DIR"] = os.path.abspath(os.path.join(
    os.path.dirname(__file__), "..", "app", "src", "main", "assets", "frontend"))
os.makedirs(os.environ["JARVIS_FILES_ROOT"], exist_ok=True)
