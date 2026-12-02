"""Device status, diagnostics and app control through native Android APIs."""
import os
import platform
import shutil
import socket
import time

from . import files, android_native

KNOWN_APPS = {
    "youtube": "com.google.android.youtube", "ইউটিউব": "com.google.android.youtube",
    "facebook": "com.facebook.katana", "ফেসবুক": "com.facebook.katana",
    "messenger": "com.facebook.orca", "মেসেঞ্জার": "com.facebook.orca",
    "whatsapp": "com.whatsapp", "হোয়াটসঅ্যাপ": "com.whatsapp",
    "chrome": "com.android.chrome", "ক্রোম": "com.android.chrome",
    "gmail": "com.google.android.gm", "জিমেইল": "com.google.android.gm",
    "maps": "com.google.android.apps.maps", "ম্যাপ": "com.google.android.apps.maps",
    "play store": "com.android.vending", "প্লে স্টোর": "com.android.vending",
    "telegram": "org.telegram.messenger", "টেলিগ্রাম": "org.telegram.messenger",
    "imo": "com.imo.android.imoim", "ইমো": "com.imo.android.imoim",
    "bkash": "com.bKash.customerapp", "বিকাশ": "com.bKash.customerapp",
    "nagad": "com.konasl.nagad", "নগদ": "com.konasl.nagad",
    "instagram": "com.instagram.android", "ইনস্টাগ্রাম": "com.instagram.android",
    "tiktok": "com.zhiliaoapp.musically", "টিকটক": "com.zhiliaoapp.musically",
    "spotify": "com.spotify.music", "netflix": "com.netflix.mediaclient",
    "settings": "com.android.settings", "সেটিংস": "com.android.settings",
    "camera": "com.android.camera", "ক্যামেরা": "com.android.camera",
    "calculator": "com.google.android.calculator", "clock": "com.google.android.deskclock",
    "calendar": "com.google.android.calendar", "photos": "com.google.android.apps.photos",
    "drive": "com.google.android.apps.docs",
}


def find_package(name: str):
    n = name.lower().strip()
    pkgs = []
    try:
        pkgs = android_native.list_packages()
    except android_native.AndroidBridgeError:
        pass
    if n in KNOWN_APPS:
        pkg = KNOWN_APPS[n]
        if not pkgs or pkg in pkgs:
            return pkg
    if "." in n and (not pkgs or n in pkgs):
        return n
    key = n.replace(" ", "")
    matches = [p for p in pkgs if key in p.lower().replace(".", "")]
    if matches:
        return sorted(matches, key=len)[0]
    return None


def open_app(name: str):
    pkg = find_package(name)
    if not pkg:
        raise android_native.AndroidBridgeError(f"'{name}' নামের অ্যাপ খুঁজে পাওয়া যায়নি")
    return android_native.launch_app(pkg)


def _meminfo():
    try:
        data = {}
        with open("/proc/meminfo") as f:
            for line in f:
                k, v = line.split(":", 1)
                data[k] = int(v.strip().split()[0]) * 1024
        return {"total": data.get("MemTotal"), "available": data.get("MemAvailable")}
    except (OSError, ValueError):
        return None


def internet_ok(host="1.1.1.1", port=53, timeout=2.5):
    try:
        socket.create_connection((host, port), timeout=timeout).close()
        return True
    except OSError:
        return False


def status(full: bool = True):
    s = {"time": time.time(), "online": internet_ok(), "native_bridge": android_native.available(), "native_android": True,
         "platform": platform.platform(), "python": platform.python_version(), "memory": _meminfo(),
         "storage": files.storage_usage(), "cpu_count": os.cpu_count()}
    try:
        s["load"] = os.getloadavg()
    except (OSError, AttributeError):
        s["load"] = None
    if full and s["native_bridge"]:
        for key, fn in (("battery", android_native.battery), ("wifi", android_native.wifi_info), ("device", android_native.device_info)):
            try:
                s[key] = fn()
            except android_native.AndroidBridgeError as e:
                s[key] = {"error": str(e)}
    else:
        try:
            s["device"] = android_native.device_info()
        except Exception:
            s["device"] = {}
    s["tools"] = {t: bool(shutil.which(t)) for t in ("ffmpeg", "tesseract", "node", "clang", "javac", "git")}
    return s


def diagnostics():
    """Health check with human-readable advice."""
    st = status()
    issues = []
    if not st["online"]:
        issues.append("ইন্টারনেট সংযোগ নেই - অনলাইন ফিচার (AI, সার্চ) কাজ করবে না")
    if not st["native_bridge"]:
        issues.append("Android Native bridge অনুপলব্ধ - অ্যাপটি বন্ধ করে আবার খুলুন")
    b = st.get("battery") or {}
    if isinstance(b, dict) and b.get("percentage") is not None:
        if b["percentage"] < 20 and b.get("status") != "CHARGING":
            issues.append(f"ব্যাটারি কম ({b['percentage']}%) - চার্জ দিন")
        if (b.get("temperature") or 0) > 42:
            issues.append(f"ব্যাটারি গরম ({b['temperature']:.1f}°C) - ফোনকে বিশ্রাম দিন")
    m = st.get("memory") or {}
    if m.get("total") and m.get("available") and m["available"] / m["total"] < 0.1:
        issues.append("RAM প্রায় পূর্ণ - অপ্রয়োজনীয় অ্যাপ বন্ধ করুন")
    for name, u in (st.get("storage") or {}).items():
        if u["total"] and u["free"] / u["total"] < 0.08:
            issues.append(f"স্টোরেজ ({name}) প্রায় পূর্ণ - {u['free'] // (1024 ** 2)} MB খালি")
    for tool, ok in st["tools"].items():
        if not ok and tool in ("ffmpeg", "tesseract"):
            issues.append(f"{tool} runtime এই standalone APK-তে bundled নয়; AI coding ও project editing চালু আছে")
    return {"status": st, "issues": issues, "healthy": not any("নেই -" in i or "কম" in i for i in issues[:2])}
