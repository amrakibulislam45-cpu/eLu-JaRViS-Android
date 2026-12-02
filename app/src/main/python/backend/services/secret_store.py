"""Android Keystore-backed secret storage with a desktop-development fallback.

On Android, values are encrypted by ApiKeyVault (AES-GCM; key protected by
Android Keystore). On desktop test/development environments, callers retain
the existing private .env behaviour. This module never logs secret values.
"""
from __future__ import annotations

import os
import re

try:  # Use Chaquopy's supported Java class bridge when running inside the APK.
    from java import jclass
    _AndroidVault = jclass("com.elu.jarvis.ApiKeyVault")
except Exception:  # pragma: no cover - exercised on desktop/dev environments
    _AndroidVault = None

KNOWN_SECRET_NAMES = (
    "GEMINI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY", "OPENAI_API_KEY",
    "EMAIL_APP_PASSWORD", "HOME_ASSISTANT_TOKEN", "VIRUSTOTAL_API_KEY",
    "JARVIS_SECRET_KEY",
)


def is_sensitive_name(name: str) -> bool:
    name = str(name or "").upper()
    return bool(re.fullmatch(r"[A-Z][A-Z0-9_]{1,80}", name)) and (
        name.endswith("_API_KEY") or name.endswith("_TOKEN") or
        name.endswith("_PASSWORD") or name == "JARVIS_SECRET_KEY"
    )


def _android_runtime() -> bool:
    return os.environ.get("JARVIS_EMBEDDED_ANDROID") == "1"


def available() -> bool:
    if _AndroidVault is None:
        return False
    try:
        return bool(_AndroidVault.isInitialized())
    except Exception:
        return False


def _require_vault_if_android() -> None:
    if _android_runtime() and not available():
        raise RuntimeError("Android Keystore vault is unavailable; refusing plaintext secret storage")


def get(name: str, default: str = "") -> str:
    _require_vault_if_android()
    if not is_sensitive_name(name):
        raise ValueError("অবৈধ secret নাম")
    if available():
        value = _AndroidVault.getSecret(name)
        return str(value) if value is not None else default
    return os.environ.get(name, default)


def set(name: str, value: str) -> bool:
    _require_vault_if_android()
    if not is_sensitive_name(name):
        raise ValueError("অবৈধ secret নাম")
    value = str(value or "")
    if available():
        if value:
            _AndroidVault.putSecret(name, value)
        else:
            _AndroidVault.deleteSecret(name)
        os.environ[name] = value
        return True
    os.environ[name] = value
    return False


def contains(name: str) -> bool:
    _require_vault_if_android()
    if not is_sensitive_name(name):
        raise ValueError("অবৈধ secret নাম")
    if not available():
        return bool(os.environ.get(name))
    return bool(_AndroidVault.containsSecret(name))


def delete(name: str) -> bool:
    return set(name, "")


def migrate_legacy_env_file(path) -> dict:
    """Move legacy plaintext secrets into Keystore, then remove only verified lines."""
    from pathlib import Path
    path = Path(path)
    if not available() or not path.exists():
        return {"migrated": 0, "available": available()}
    original = path.read_text(encoding="utf-8").splitlines()
    kept, migrated, removed = [], 0, 0
    for line in original:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in line:
            kept.append(line)
            continue
        name, value = line.split("=", 1)
        name, value = name.strip(), value.strip().strip('"').strip("'")
        if not is_sensitive_name(name):
            kept.append(line)
            continue
        if value and not contains(name):
            set(name, value)
            if get(name, "") != value:
                raise RuntimeError(f"Secret migration verification failed for {name}")
            migrated += 1
        elif not contains(name):
            # Empty template values are not secrets and need no vault record.
            os.environ.setdefault(name, "")
        elif contains(name):
            os.environ[name] = get(name, "")
        removed += 1
    if removed:
        temp = path.with_suffix(path.suffix + ".migrating")
        temp.write_text("\n".join(kept) + "\n", encoding="utf-8")
        try:
            temp.chmod(0o600)
        except OSError:
            pass
        temp.replace(path)
    return {"migrated": migrated, "removed": removed, "available": True}


def bootstrap() -> bool:
    """Load known Android-encrypted values into process memory for provider adapters."""
    if not available():
        return False
    for name in KNOWN_SECRET_NAMES:
        os.environ[name] = get(name, "")
    return True


# Public for tests and diagnostics; never returns the values themselves.
def storage_status() -> dict:
    return {"backend": "android_keystore_aes_gcm" if available() else "development_env_fallback",
            "encrypted_on_device": available()}
