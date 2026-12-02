# Backend regression tests

The original service/API regression tests are retained from the supplied source project.

Run in a Python environment with `requirements-android.txt` installed:

```sh
PYTHONPATH=app/src/main/python python -m unittest discover -s tests -v
```

The Android runtime adapter functions require an actual Android device and are not exercised by host-side tests. The Python preview runner intentionally supports only a restricted, safe syntax subset; full external-language runtime tests are not available in the standalone APK.
