"""
Security & privacy tools (offline unless VirusTotal key is set):
  - Strong password generator + strength checker
  - Phishing / suspicious link detector (heuristics)
  - Suspicious file analysis (type check, hash, optional VirusTotal lookup)
  - Data encryption for secret notes (Fernet/AES via `cryptography`)
  - Backup export
"""
import base64
import hashlib
import ipaddress
import json
import math
import re
import secrets
import string
import time
import urllib.parse
import zipfile
from pathlib import Path

import requests

from .. import config
from .. import database as db
from ..config import env


class SecurityError(Exception):
    pass


# ---------------- Passwords ----------------
def generate_password(length: int = 16, symbols: bool = True) -> str:
    length = max(8, min(128, length))
    alphabet = string.ascii_letters + string.digits + ("!@#$%^&*()-_=+[]{}?" if symbols else "")
    while True:
        pw = "".join(secrets.choice(alphabet) for _ in range(length))
        if (any(c.islower() for c in pw) and any(c.isupper() for c in pw) and any(c.isdigit() for c in pw)
                and (not symbols or any(not c.isalnum() for c in pw))):
            return pw


COMMON = {"123456", "password", "12345678", "qwerty", "123456789", "111111", "abc123", "1234567",
          "password1", "12345", "iloveyou", "admin", "welcome", "bangladesh", "000000"}


def password_strength(pw: str) -> dict:
    pool = 0
    pool += 26 if re.search(r"[a-z]", pw) else 0
    pool += 26 if re.search(r"[A-Z]", pw) else 0
    pool += 10 if re.search(r"\d", pw) else 0
    pool += 32 if re.search(r"[^\w]", pw) else 0
    entropy = len(pw) * math.log2(pool) if pool else 0
    tips = []
    if len(pw) < 12:
        tips.append("কমপক্ষে ১২ অক্ষর ব্যবহার করুন")
    if not re.search(r"[A-Z]", pw):
        tips.append("বড় হাতের অক্ষর যোগ করুন")
    if not re.search(r"\d", pw):
        tips.append("সংখ্যা যোগ করুন")
    if not re.search(r"[^\w]", pw):
        tips.append("চিহ্ন (!@#) যোগ করুন")
    if re.search(r"(.)\1\1", pw):
        tips.append("একই অক্ষর বারবার ব্যবহার করবেন না")
    if pw.lower() in COMMON:
        entropy = 5
        tips.insert(0, "এটি খুবই প্রচলিত পাসওয়ার্ড!")
    level = "খুব দুর্বল" if entropy < 28 else "দুর্বল" if entropy < 45 else "মাঝারি" if entropy < 60 else \
        "শক্তিশালী" if entropy < 80 else "খুব শক্তিশালী"
    return {"entropy_bits": round(entropy, 1), "level": level, "score": min(100, int(entropy * 1.25)), "tips": tips}


# ---------------- Links ----------------
SHORTENERS = {"bit.ly", "tinyurl.com", "t.co", "goo.gl", "ow.ly", "is.gd", "buff.ly", "cutt.ly", "rb.gy", "tiny.cc"}
BRANDS = ["paypal", "facebook", "google", "apple", "microsoft", "amazon", "bkash", "nagad", "rocket", "netflix",
          "instagram", "whatsapp", "binance", "dutchbangla", "bracbank", "gmail", "outlook", "icloud"]
BAD_TLDS = {"zip", "mov", "xyz", "top", "click", "work", "support", "country", "gq", "tk", "ml", "cf", "ga", "rest"}
SUS_WORDS = ["login", "verify", "update", "secure", "account", "wallet", "bonus", "free", "gift", "prize",
             "confirm", "password", "unlock", "suspend", "urgent", "claim", "reward"]


def check_link(url: str) -> dict:
    raw = url.strip()
    if not re.match(r"^[a-z]+://", raw, re.I):
        raw = "http://" + raw
    p = urllib.parse.urlparse(raw)
    host = (p.hostname or "").lower()
    reasons, score = [], 0
    if p.scheme != "https":
        score += 15
        reasons.append("HTTPS নেই (এনক্রিপ্টেড নয়)")
    try:
        ipaddress.ip_address(host)
        score += 30
        reasons.append("ডোমেইনের বদলে সরাসরি IP ঠিকানা")
    except ValueError:
        pass
    if "@" in p.netloc:
        score += 30
        reasons.append("URL-এ '@' চিহ্ন (আসল ঠিকানা লুকানোর কৌশল)")
    if host.startswith("xn--") or ".xn--" in host:
        score += 25
        reasons.append("Punycode ডোমেইন (দেখতে একই রকম নকল অক্ষর হতে পারে)")
    if host in SHORTENERS:
        score += 15
        reasons.append("শর্ট লিংক - আসল গন্তব্য লুকানো")
    tld = host.rsplit(".", 1)[-1] if "." in host else ""
    if tld in BAD_TLDS:
        score += 15
        reasons.append(f"সন্দেহজনক ডোমেইন এক্সটেনশন .{tld}")
    if host.count(".") >= 4:
        score += 10
        reasons.append("অনেক বেশি সাবডোমেইন")
    if host.count("-") >= 3:
        score += 10
        reasons.append("ডোমেইনে অনেক হাইফেন")
    reg = ".".join(host.split(".")[-2:])
    for b in BRANDS:
        if b in host and not reg.startswith(b):
            score += 30
            reasons.append(f"'{b}' নাম ব্যবহার করা হয়েছে কিন্তু আসল ডোমেইন নয় ({reg})")
            break
    words = [w for w in SUS_WORDS if w in raw.lower()]
    if words:
        score += 5 * len(words)
        reasons.append("সন্দেহজনক শব্দ: " + ", ".join(words))
    if len(raw) > 120:
        score += 10
        reasons.append("অস্বাভাবিক লম্বা URL")
    score = min(score, 100)
    verdict = "নিরাপদ মনে হচ্ছে" if score < 25 else "সতর্ক থাকুন" if score < 55 else "ঝুঁকিপূর্ণ - খুলবেন না"
    return {"url": url, "host": host, "risk_score": score, "verdict": verdict, "reasons": reasons}


# ---------------- Files ----------------
MAGIC = [
    (b"MZ", "Windows executable (.exe)"), (b"\x7fELF", "Linux executable (ELF)"),
    (b"PK\x03\x04", "ZIP/APK/Office"), (b"%PDF", "PDF"), (b"\x89PNG", "PNG image"), (b"\xff\xd8\xff", "JPEG image"),
    (b"GIF8", "GIF image"), (b"Rar!", "RAR archive"), (b"7z\xbc\xaf", "7z archive"), (b"dex\n", "Android DEX"),
]
RISKY_EXT = {".exe", ".bat", ".cmd", ".scr", ".js", ".vbs", ".ps1", ".apk", ".jar", ".msi", ".sh", ".dll", ".com"}


def analyze_file(path: Path) -> dict:
    path = Path(path)
    data = path.read_bytes()
    head = data[:16]
    kind = next((name for sig, name in MAGIC if head.startswith(sig)), "Unknown / text")
    sha = hashlib.sha256(data).hexdigest()
    reasons, score = [], 0
    ext = path.suffix.lower()
    if ext in RISKY_EXT:
        score += 30
        reasons.append(f"{ext} ফাইল চালালে ডিভাইসে কোড রান হতে পারে")
    if re.search(r"\.(pdf|jpg|png|docx?|txt)\.(exe|apk|scr|js|bat)$", path.name.lower()):
        score += 40
        reasons.append("দ্বৈত এক্সটেনশন (নকল ফাইল টাইপ)")
    if ext in (".jpg", ".png", ".pdf", ".txt") and kind in ("Windows executable (.exe)", "Linux executable (ELF)"):
        score += 50
        reasons.append("এক্সটেনশন আর আসল ফাইল টাইপ মিলছে না")
    if kind == "ZIP/APK/Office" and ext not in (".zip", ".apk", ".docx", ".xlsx", ".pptx", ".jar", ".xapk"):
        try:
            with zipfile.ZipFile(path) as z:
                names = z.namelist()
            if "AndroidManifest.xml" in names:
                score += 25
                reasons.append("ভিতরে Android অ্যাপ (APK) আছে")
        except zipfile.BadZipFile:
            pass
    text = data[:200000].decode("latin-1", errors="ignore").lower()
    for pat, why in ((r"powershell", "PowerShell কমান্ড"), (r"eval\(", "eval() কোড"),
                     (r"base64_decode|frombase64string", "এনকোড করা লুকানো কোড"),
                     (r"/javascript|/openaction", "PDF-এ স্বয়ংক্রিয় JavaScript")):
        if re.search(pat, text):
            score += 15
            reasons.append(why)
    result = {"name": path.name, "size": len(data), "detected_type": kind, "sha256": sha,
              "risk_score": min(score, 100), "reasons": reasons, "virustotal": None}
    key = env("VIRUSTOTAL_API_KEY")
    if key:
        try:
            r = requests.get(f"https://www.virustotal.com/api/v3/files/{sha}", headers={"x-apikey": key}, timeout=20)
            if r.status_code == 200:
                stats = r.json()["data"]["attributes"]["last_analysis_stats"]
                result["virustotal"] = stats
                if stats.get("malicious", 0) > 0:
                    result["risk_score"] = max(result["risk_score"], 90)
                    reasons.append(f"VirusTotal: {stats['malicious']} টি অ্যান্টিভাইরাস ক্ষতিকর বলেছে")
            elif r.status_code == 404:
                result["virustotal"] = "VirusTotal-এ এই ফাইলটি আগে স্ক্যান হয়নি"
        except requests.RequestException as e:
            result["virustotal"] = f"lookup failed: {e}"
    s = result["risk_score"]
    result["verdict"] = "নিরাপদ মনে হচ্ছে" if s < 25 else "সতর্ক থাকুন" if s < 55 else "ঝুঁকিপূর্ণ"
    return result


# ---------------- Encryption ----------------
def _fernet():
    try:
        from cryptography.fernet import Fernet
    except ImportError:
        raise SecurityError("এনক্রিপশনের জন্য চালান: pkg install python-cryptography")
    key_file = config.DATA_DIR / ".vault.key"
    if not key_file.exists():
        key_file.write_bytes(Fernet.generate_key())
        try:
            key_file.chmod(0o600)
        except OSError:
            pass
    return Fernet(key_file.read_bytes())


def encrypt(text: str) -> str:
    return _fernet().encrypt(text.encode()).decode()


def decrypt(token: str) -> str:
    return _fernet().decrypt(token.encode()).decode()


# ---------------- Backup / privacy ----------------
BACKUP_TABLES = ["memories", "tasks", "reminders", "notes", "events", "expenses", "budgets", "automations",
                 "devices", "conversations", "messages", "learning", "calc_history"]


def export_backup() -> Path:
    data = {t: db.query(f"SELECT * FROM {t}") for t in BACKUP_TABLES}
    data["_meta"] = {"app": config.APP_NAME, "version": config.APP_VERSION, "exported_at": time.time()}
    out = config.GENERATED_DIR / f"jarvis_backup_{time.strftime('%Y%m%d_%H%M%S')}.json"
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def wipe_table(table: str):
    if table not in BACKUP_TABLES + ["notifications", "login_events", "automation_logs"]:
        raise SecurityError("অজানা ডেটা টাইপ")
    db.execute(f"DELETE FROM {table}")


def login_history(limit: int = 30):
    return db.query("SELECT * FROM login_events ORDER BY id DESC LIMIT ?", (limit,))


def b64(s: bytes) -> str:
    return base64.b64encode(s).decode()
