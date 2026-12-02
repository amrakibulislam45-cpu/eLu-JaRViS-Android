"""Isolated test environment: temp data dir, no scheduler, no real AI keys."""
import os
import tempfile

TMP = tempfile.mkdtemp(prefix="jarvis_test_")
os.environ["JARVIS_DATA_DIR"] = TMP
os.environ["JARVIS_FILES_ROOT"] = os.path.join(TMP, "storage")
os.environ["JARVIS_NO_SCHEDULER"] = "1"
for k in ("GEMINI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY", "OPENAI_API_KEY"):
    os.environ[k] = ""
os.environ["OLLAMA_ENABLED"] = "0"
os.makedirs(os.environ["JARVIS_FILES_ROOT"], exist_ok=True)
