"""Native Android bridge for the standalone eLu JaRViS application.

Device operations are delegated directly to the Java AndroidBridge class packaged
inside the APK. No external app, terminal or command-line tool is required.
"""
from __future__ import annotations
import json

class AndroidBridgeError(RuntimeError):
    pass


def _bridge():
    try:
        from java import jclass
        return jclass("com.elu.jarvis.AndroidBridge")
    except Exception as exc:
        raise AndroidBridgeError("Android Native bridge প্রস্তুত নয়: " + str(exc))


def _json(value):
    try:
        return json.loads(str(value))
    except Exception as exc:
        raise AndroidBridgeError("Android bridge থেকে JSON response পড়া যায়নি: " + str(exc))


def available(feature: str = "native") -> bool:
    """Return whether the embedded Android bridge exposes a feature API."""
    supported = {
        "battery", "wifi", "location", "notify", "toast", "tts", "vibrate",
        "torch", "volume", "brightness", "clipboard_get", "clipboard_set",
        "camera_info", "sms_list", "sms_send", "contacts", "call_log",
        "phone_call", "open_url", "open_file", "share_file", "wake_lock",
        "native",
    }
    if str(feature or "native") not in supported:
        return False
    try:
        _bridge()
        return True
    except AndroidBridgeError:
        return False


def run(args, timeout=30, parse_json=False, input_text=None):
    raise AndroidBridgeError("এই কমান্ডভিত্তিক API standalone Android build-এ ব্যবহার করা হয় না; native Android feature ব্যবহার করুন।")


def battery(): return _json(_bridge().batteryJson())
def wifi_info(): return _json(_bridge().wifiJson())
def location():
    data = _json(_bridge().locationJson())
    if not data: raise AndroidBridgeError("শেষ জানা অবস্থান নেই। Location permission ও Location service চালু করুন।")
    return data
def device_info(): return _json(_bridge().deviceJson())
def notify(title, content, nid="jarvis", sound=True): return _bridge().notifyUser(str(title), str(content), str(nid), bool(sound))
def toast(text): return _bridge().toast(str(text))
def speak(text, lang=None, rate=1.0, pitch=1.0): return _bridge().speak(str(text), str(lang or "bn-BD"), float(rate), float(pitch))
def stop_speaking(): return _bridge().stopSpeaking()
def vibrate(ms=400): return _bridge().vibrate(int(ms))
def torch(on): return _bridge().torch(bool(on))
def volume(stream=None, level=None):
    if stream is None: return _json(_bridge().volumeJson())
    if level is None: raise AndroidBridgeError("Volume level উল্লেখ করুন")
    return _bridge().setVolume(str(stream), int(level))
def brightness(level): return _bridge().setBrightness(max(0, min(255, int(level))))
def clipboard_get(): return str(_bridge().clipboardGet())
def clipboard_set(text): return _bridge().clipboardSet(str(text))
def speech_to_text():
    raise AndroidBridgeError("Android-এর live speech recognition UI-তে Browser Speech Recognition ব্যবহার করুন; বিকল্প হিসেবে Cloud Whisper চালু করুন।")
def camera_photo(path, camera_id=0):
    raise AndroidBridgeError("Camera capture UI-তে Android Camera permission-সহ সরাসরি চালু করুন।")
def camera_info(): return _json(_bridge().cameraInfoJson())
def sms_list(limit=20, box="inbox"): return _json(_bridge().smsListJson(int(limit), str(box)))
def sms_send(number, text): return _bridge().sendSms(str(number), str(text))
def contacts(): return _json(_bridge().contactsJson())
def call_log(limit=20): return _json(_bridge().callLogJson(int(limit)))
def phone_call(number): return _bridge().phoneCall(str(number))
def open_url(url): return _bridge().openUrl(str(url))
def open_file(path): return _bridge().openFile(str(path))
def share_file(path): return _bridge().shareFile(str(path))
def list_packages(include_system=True): return _json(_bridge().listPackagesJson(bool(include_system)))
def launch_app(package): return _bridge().launchApp(str(package))
def set_alarm(hour, minute, message="eLu JaRViS"): return _bridge().setAlarm(int(hour), int(minute), str(message))
def open_settings(panel="settings"): return _bridge().openSettings(str(panel))
def wake_lock(on=True): return _bridge().wakeLock(bool(on))
