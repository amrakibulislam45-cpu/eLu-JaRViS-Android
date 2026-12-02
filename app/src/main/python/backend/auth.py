"""
Authentication: one local owner account protected by a PIN/password.
Passwords are hashed with PBKDF2-SHA256 (Python standard library).
"""
import hashlib
import hmac
import secrets
import time
from functools import wraps

from flask import jsonify, request, session

from . import database as db

ITERATIONS = 200_000
MAX_FAILS = 5
LOCK_SECONDS = 120
_fail_counter = {}


def hash_password(password: str, salt: str = None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), ITERATIONS)
    return digest.hex(), salt


def verify_password(password: str, pass_hash: str, salt: str) -> bool:
    digest, _ = hash_password(password, salt)
    return hmac.compare_digest(digest, pass_hash)


def has_owner() -> bool:
    return db.query_one("SELECT id FROM users LIMIT 1") is not None


def create_owner(username: str, password: str):
    if has_owner():
        raise ValueError("অ্যাকাউন্ট আগেই তৈরি করা হয়েছে।")
    username = (username or "").strip()
    if len(username) < 3:
        raise ValueError("ইউজারনেম কমপক্ষে ৩ অক্ষরের হতে হবে।")
    if len(username) > 32:
        raise ValueError("ইউজারনেম সর্বোচ্চ ৩২ অক্ষরের হতে পারে।")
    if len(password or "") < 4:
        raise ValueError("পিন/পাসওয়ার্ড কমপক্ষে ৪ অক্ষরের হতে হবে।")
    h, s = hash_password(password)
    return db.execute(
        "INSERT INTO users(username,pass_hash,salt,created_at) VALUES(?,?,?,?)",
        (username, h, s, db.now()),
    )


def _log_login(username, success):
    db.execute(
        "INSERT INTO login_events(username,success,ip,agent,created_at) VALUES(?,?,?,?,?)",
        (username, 1 if success else 0, request.remote_addr or "", (request.user_agent.string or "")[:200], db.now()),
    )


def login(username: str, password: str):
    ip = request.remote_addr or "local"
    fails, until = _fail_counter.get(ip, (0, 0))
    if until and time.time() < until:
        return False, f"অনেকবার ভুল হয়েছে। {int(until - time.time())} সেকেন্ড পরে চেষ্টা করুন।"
    user = db.query_one("SELECT * FROM users WHERE username=?", (username.strip(),))
    ok = bool(user) and verify_password(password, user["pass_hash"], user["salt"])
    _log_login(username, ok)
    if not ok:
        fails += 1
        if fails >= MAX_FAILS:
            _fail_counter[ip] = (0, time.time() + LOCK_SECONDS)
            db.add_notification("Security Alert", f"{MAX_FAILS} বার ভুল লগইন চেষ্টা হয়েছে ({ip})", "danger")
        else:
            _fail_counter[ip] = (fails, 0)
        return False, "ইউজারনেম বা পিন ভুল।"
    _fail_counter.pop(ip, None)
    session.clear()
    session["uid"] = user["id"]
    session["username"] = user["username"]
    session.permanent = True
    return True, "ok"


def change_password(old: str, new: str):
    user = db.query_one("SELECT * FROM users WHERE id=?", (session.get("uid"),))
    if not user or not verify_password(old, user["pass_hash"], user["salt"]):
        raise ValueError("পুরোনো পিন ভুল।")
    if len(new) < 4:
        raise ValueError("নতুন পিন কমপক্ষে ৪ অক্ষর হতে হবে।")
    h, s = hash_password(new)
    db.execute("UPDATE users SET pass_hash=?, salt=? WHERE id=?", (h, s, user["id"]))


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("uid"):
            return jsonify({"ok": False, "error": "auth_required"}), 401
        return fn(*args, **kwargs)
    return wrapper
