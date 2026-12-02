"""Capability-aware voice orchestration and guarded voice state machine.

This module makes decisions only from reported capabilities and explicit user
preferences. It never assumes an engine is offline or available merely because
an engine name is configured.
"""
from __future__ import annotations

import threading
import time
from collections import deque

STATES = {
    "IDLE", "LISTENING", "WAKE_WORD_DETECTED", "SPEECH_DETECTED", "RECORDING",
    "TRANSCRIBING", "PROCESSING", "THINKING", "GENERATING_RESPONSE", "SPEAKING",
    "INTERRUPTED", "PAUSED", "FALLBACK", "ERROR",
}

_TRANSITIONS = {
    "IDLE": {"LISTENING", "WAKE_WORD_DETECTED", "PROCESSING", "THINKING", "SPEAKING", "ERROR"},
    "LISTENING": {"WAKE_WORD_DETECTED", "SPEECH_DETECTED", "RECORDING", "TRANSCRIBING", "IDLE", "INTERRUPTED", "PAUSED", "ERROR", "FALLBACK"},
    "WAKE_WORD_DETECTED": {"LISTENING", "RECORDING", "IDLE", "ERROR", "FALLBACK"},
    "SPEECH_DETECTED": {"RECORDING", "TRANSCRIBING", "IDLE", "ERROR", "FALLBACK"},
    "RECORDING": {"TRANSCRIBING", "IDLE", "INTERRUPTED", "PAUSED", "ERROR", "FALLBACK"},
    "TRANSCRIBING": {"PROCESSING", "THINKING", "IDLE", "FALLBACK", "ERROR"},
    "PROCESSING": {"THINKING", "GENERATING_RESPONSE", "SPEAKING", "IDLE", "FALLBACK", "ERROR"},
    "THINKING": {"GENERATING_RESPONSE", "SPEAKING", "IDLE", "FALLBACK", "ERROR"},
    "GENERATING_RESPONSE": {"SPEAKING", "IDLE", "INTERRUPTED", "FALLBACK", "ERROR"},
    "SPEAKING": {"INTERRUPTED", "PAUSED", "IDLE", "ERROR", "FALLBACK"},
    "INTERRUPTED": {"LISTENING", "PROCESSING", "IDLE", "ERROR", "FALLBACK"},
    "PAUSED": {"LISTENING", "SPEAKING", "IDLE", "ERROR", "FALLBACK"},
    "FALLBACK": {"LISTENING", "TRANSCRIBING", "PROCESSING", "SPEAKING", "IDLE", "ERROR"},
    "ERROR": {"IDLE", "LISTENING"},
}
for _state in STATES:
    _TRANSITIONS[_state].add("IDLE")

DEFAULT_SETTINGS = {
    "mode": "AUTO",
    "stt": "auto",
    "tts": "auto",
    "lang": "bn-BD",
    "allow_cloud_audio": False,
    "profile": "Sweet Companion",
    "speed_mode": "auto",
    "rate": 1.0,
    "pitch": 1.0,
    "auto_speak": True,
    "wake": False,
    "continuous": False,
}
ALLOWED_MODES = {"AUTO", "LOCAL_ONLY", "PREMIUM_CLOUD", "MANUAL_PROVIDER", "LOW_POWER", "DATA_SAVER"}
ALLOWED_STT = {"auto", "android", "browser", "cloud"}
ALLOWED_TTS = {"auto", "native", "browser"}
ALLOWED_SPEED = {"auto", "slow", "normal", "fast", "custom"}


class InvalidVoiceTransition(ValueError):
    pass


class VoiceStateMachine:
    def __init__(self, history_size: int = 40):
        self._lock = threading.RLock()
        self._state = "IDLE"
        self._updated_at = time.time()
        self._history = deque(maxlen=history_size)

    def transition(self, next_state: str, reason: str = "") -> dict:
        next_state = str(next_state or "").strip().upper()
        if next_state not in STATES:
            raise InvalidVoiceTransition("অজানা voice state")
        with self._lock:
            current = self._state
            if next_state != current and next_state not in _TRANSITIONS[current]:
                raise InvalidVoiceTransition(f"অবৈধ voice transition: {current} → {next_state}")
            now = time.time()
            item = {"from": current, "to": next_state, "at": now, "reason": str(reason or "")[:120]}
            if next_state != current:
                self._state = next_state
                self._updated_at = now
                self._history.append(item)
            return self.snapshot()

    def snapshot(self) -> dict:
        with self._lock:
            return {"state": self._state, "updated_at": self._updated_at,
                    "allowed_next": sorted(_TRANSITIONS[self._state]),
                    "history": list(self._history)}


STATE_MACHINE = VoiceStateMachine()


def validate_settings(existing: dict | None, incoming: dict | None) -> dict:
    current = {**DEFAULT_SETTINGS, **(existing if isinstance(existing, dict) else {})}
    incoming = incoming if isinstance(incoming, dict) else {}
    for key, value in incoming.items():
        if key not in DEFAULT_SETTINGS:
            continue
        if key == "mode":
            value = str(value).upper()
            if value not in ALLOWED_MODES:
                raise ValueError("অজানা voice mode")
        elif key == "stt":
            value = str(value).lower()
            if value not in ALLOWED_STT:
                raise ValueError("অজানা speech recognition engine")
        elif key == "tts":
            value = str(value).lower()
            if value not in ALLOWED_TTS:
                raise ValueError("অজানা text-to-speech engine")
        elif key == "speed_mode":
            value = str(value).lower()
            if value not in ALLOWED_SPEED:
                raise ValueError("অজানা speech speed mode")
        elif key in ("rate", "pitch"):
            try:
                value = float(value)
            except (TypeError, ValueError):
                raise ValueError(f"{key} সঠিক সংখ্যা হতে হবে")
            if not 0.5 <= value <= 2.0:
                raise ValueError(f"{key} ০.৫ থেকে ২.০-এর মধ্যে হতে হবে")
        elif key in ("allow_cloud_audio", "auto_speak", "wake", "continuous"):
            value = bool(value)
        elif key in ("lang", "profile"):
            value = str(value).strip()[:80]
            if not value:
                raise ValueError(f"{key} খালি রাখা যাবে না")
        current[key] = value
    if current["mode"] == "LOCAL_ONLY":
        # The stored consent remains user-controlled; LOCAL_ONLY still blocks cloud routing.
        pass
    return current


def adaptive_rate(text: str, settings: dict | None = None, intent: str = "auto") -> float:
    """Return a suggested rate; a user's non-auto choice always wins."""
    settings = {**DEFAULT_SETTINGS, **(settings if isinstance(settings, dict) else {})}
    mode = str(settings.get("speed_mode", "auto")).lower()
    if mode == "slow":
        return 0.8
    if mode == "normal":
        return 1.0
    if mode == "fast":
        return 1.2
    if mode == "custom":
        return float(settings.get("rate", 1.0))
    intent = str(intent or "auto").lower()
    if intent in ("important", "instruction", "complex", "emotional"):
        value = 0.88
    elif intent in ("quick", "command"):
        value = 1.14
    elif intent in ("urgent", "notification"):
        value = 1.05
    elif intent == "story":
        value = 0.94
    else:
        value = 0.94 if len(str(text or "")) > 700 else 1.0
    return max(0.5, min(2.0, value))


def choose_engine(task: str, settings: dict | None, capabilities: dict | None,
                  network_available: bool = True, battery_percent: int | None = None) -> dict:
    """Select an engine using only capabilities explicitly reported by the client."""
    settings = {**DEFAULT_SETTINGS, **(settings if isinstance(settings, dict) else {})}
    caps = capabilities if isinstance(capabilities, dict) else {}
    mode = str(settings.get("mode", "AUTO")).upper()
    selected = str(settings.get("stt" if task == "stt" else "tts", "auto")).lower()
    cloud_allowed = bool(settings.get("allow_cloud_audio")) and mode not in ("LOCAL_ONLY", "DATA_SAVER", "LOW_POWER")

    try:
        battery_percent = int(battery_percent) if battery_percent is not None else None
    except (TypeError, ValueError):
        battery_percent = None
    if mode in ("LOW_POWER", "DATA_SAVER") and battery_percent is not None and battery_percent <= 20:
        network_available = False

    if task == "stt":
        android_available = bool(caps.get("android_recognition_available"))
        android_local = bool(caps.get("android_on_device_available"))
        browser_available = bool(caps.get("browser_recognition_available"))
        if mode == "LOCAL_ONLY":
            if android_local:
                return {"available": True, "engine": "android_on_device", "processing": "local",
                        "reason": "ডিভাইসে on-device recognition উপলভ্য"}
            return {"available": False, "engine": None, "processing": "local",
                    "reason": "LOCAL_ONLY সক্রিয়; নিশ্চিত on-device STT উপলভ্য নয়"}
        choice = selected
        if mode == "PREMIUM_CLOUD":
            choice = "cloud"
        if choice == "auto":
            if android_local:
                choice = "android"
            elif android_available and cloud_allowed:
                choice = "android"
            elif browser_available and cloud_allowed:
                choice = "browser"
            elif cloud_allowed and network_available:
                choice = "cloud"
            else:
                choice = "unavailable"
        if choice == "android" and android_available:
            local = android_local
            if not local and not cloud_allowed:
                return {"available": False, "engine": None, "processing": "unknown",
                        "reason": "Android recognizer-এর processing locality নিশ্চিত নয়; explicit cloud audio permission দরকার"}
            return {"available": True, "engine": "android_on_device" if local else "android_speech_recognizer",
                    "processing": "local" if local else "unknown",
                    "reason": "on-device recognition" if local else "Android service ব্যবহৃত হবে; local/cloud অবস্থান নিশ্চিত নয়"}
        if choice == "browser" and browser_available:
            if not cloud_allowed:
                return {"available": False, "engine": None, "processing": "unknown",
                        "reason": "Browser SpeechRecognition-এর processing locality নিশ্চিত নয়; explicit cloud audio permission দরকার"}
            return {"available": True, "engine": "browser_speech_recognition", "processing": "unknown",
                    "reason": "Browser SpeechRecognition-এর processing locality browser/provider নির্ধারণ করে"}
        if choice == "cloud":
            if not cloud_allowed:
                return {"available": False, "engine": None, "processing": "cloud",
                        "reason": "এই mode-এ cloud audio permission সক্রিয় নয় বা অনুমোদিত নয়"}
            if mode == "LOCAL_ONLY" or not network_available:
                return {"available": False, "engine": None, "processing": "cloud",
                        "reason": "Cloud STT-এর জন্য অনুমতি ও network দুটোই দরকার"}
            return {"available": True, "engine": "cloud_transcription", "processing": "cloud",
                    "reason": "ব্যবহারকারীর cloud audio অনুমতি সক্রিয়"}
        return {"available": False, "engine": None, "processing": "unknown", "reason": "সমর্থিত STT engine উপলভ্য নয়"}

    if task == "tts":
        native_available = bool(caps.get("native_tts_available"))
        browser_available = bool(caps.get("browser_tts_available"))
        choice = "native" if mode in ("LOCAL_ONLY", "LOW_POWER", "DATA_SAVER") else selected
        if mode == "PREMIUM_CLOUD":
            return {"available": False, "engine": None, "processing": "cloud",
                    "reason": "এই build-এ cloud neural TTS adapter সংযুক্ত নয়"}
        if choice == "auto":
            choice = "native" if native_available else "browser"
        if choice == "native" and native_available:
            return {"available": True, "engine": "android_native_tts", "processing": "local",
                    "reason": "Android device TTS service উপলভ্য"}
        if choice == "browser" and browser_available:
            return {"available": True, "engine": "browser_speech_synthesis", "processing": "local_or_device_service",
                    "reason": "Installed browser/device voice ব্যবহার হবে; ভাষা ও voice capability আলাদা করে যাচাই করতে হবে"}
        return {"available": False, "engine": None, "processing": "unknown", "reason": "সমর্থিত TTS engine উপলভ্য নয়"}

    raise ValueError("task হবে stt অথবা tts")
