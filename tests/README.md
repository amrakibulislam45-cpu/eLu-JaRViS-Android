# Backend regression tests

The original service/API regression tests are retained from the supplied source project.

Run in a Python environment with `requirements-android.txt` installed:

```sh
python tests/run_all.py
```

The Android runtime adapter functions require an actual Android device and are not exercised by host-side tests. The Python preview runner intentionally supports only a restricted, safe syntax subset; full external-language runtime tests are not available in the standalone APK.

`tests/test_llm_models.py` reproduces the real-world provider errors (Gemini 404 "no longer available",
Groq `model_not_found`, OpenRouter "no longer free") with a fake HTTP layer and checks that the app
switches to a working model by itself. It needs no network and no API keys.
