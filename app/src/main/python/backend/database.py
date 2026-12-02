"""
SQLite database layer (built into Python - no server needed, works offline inside the Android app).
"""
import json
import sqlite3
import threading
import time
from contextlib import contextmanager

from . import config

_lock = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT
);
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    pass_hash TEXT NOT NULL,
    salt TEXT NOT NULL,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS login_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT, success INTEGER, ip TEXT, agent TEXT, created_at REAL
);
CREATE TABLE IF NOT EXISTS conversations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT, mode TEXT DEFAULT 'chat',
    created_at REAL, updated_at REAL
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL,
    role TEXT NOT NULL, content TEXT NOT NULL,
    meta TEXT, created_at REAL,
    FOREIGN KEY(conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_messages_conv ON messages(conversation_id);
CREATE TABLE IF NOT EXISTS memories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT DEFAULT 'fact',      -- fact | preference | profile | note
    content TEXT NOT NULL,
    tags TEXT DEFAULT '',
    importance INTEGER DEFAULT 1,
    created_at REAL, updated_at REAL
);
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL, details TEXT DEFAULT '',
    priority INTEGER DEFAULT 2,     -- 1 high, 2 normal, 3 low
    status TEXT DEFAULT 'todo',     -- todo | doing | done
    progress INTEGER DEFAULT 0,
    due_at REAL, category TEXT DEFAULT 'task',  -- task | routine
    created_at REAL, completed_at REAL
);
CREATE TABLE IF NOT EXISTS reminders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL, message TEXT DEFAULT '',
    remind_at REAL NOT NULL,
    repeat TEXT DEFAULT 'none',     -- none | daily | weekly | monthly | yearly
    kind TEXT DEFAULT 'reminder',   -- reminder | birthday | special
    speak INTEGER DEFAULT 1,
    active INTEGER DEFAULT 1,
    last_fired REAL, created_at REAL
);
CREATE TABLE IF NOT EXISTS notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT, body TEXT, tags TEXT DEFAULT '',
    encrypted INTEGER DEFAULT 0,
    created_at REAL, updated_at REAL
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL, location TEXT DEFAULT '', details TEXT DEFAULT '',
    start_at REAL NOT NULL, end_at REAL,
    created_at REAL
);
CREATE TABLE IF NOT EXISTS expenses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT DEFAULT 'expense',    -- expense | income
    amount REAL NOT NULL, category TEXT DEFAULT 'other',
    note TEXT DEFAULT '', spent_at REAL, created_at REAL
);
CREATE TABLE IF NOT EXISTS budgets (
    month TEXT PRIMARY KEY,          -- YYYY-MM
    amount REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS calc_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    expression TEXT, result TEXT, created_at REAL
);
CREATE TABLE IF NOT EXISTS automations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    trigger_type TEXT NOT NULL,     -- daily | interval | battery_below
    trigger_value TEXT NOT NULL,    -- 'HH:MM' | minutes | percent
    action_type TEXT NOT NULL,      -- notify | speak | ai_prompt | daily_report | organize_folder | device | webhook
    action_value TEXT DEFAULT '',
    enabled INTEGER DEFAULT 1,
    last_run REAL, last_result TEXT,
    created_at REAL
);
CREATE TABLE IF NOT EXISTS automation_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    automation_id INTEGER, ok INTEGER, result TEXT, created_at REAL
);
CREATE TABLE IF NOT EXISTS devices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL, room TEXT DEFAULT '',
    kind TEXT DEFAULT 'light',      -- light | fan | ac | tv | lock | speaker | camera | sensor | other
    protocol TEXT DEFAULT 'http',   -- http | homeassistant | tasmota | shelly
    config TEXT DEFAULT '{}',       -- JSON
    state TEXT DEFAULT 'unknown',
    last_seen REAL, created_at REAL
);
CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT, body TEXT, level TEXT DEFAULT 'info',
    seen INTEGER DEFAULT 0, created_at REAL
);
CREATE TABLE IF NOT EXISTS pending_actions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tool TEXT NOT NULL, args TEXT NOT NULL, summary TEXT,
    status TEXT DEFAULT 'pending',  -- pending | approved | rejected | done | failed
    result TEXT, created_at REAL
);
CREATE TABLE IF NOT EXISTS learning (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    subject TEXT, topic TEXT, score INTEGER, total INTEGER, created_at REAL
);
"""


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(config.DB_PATH), check_same_thread=False, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


_conn = None


def get_conn() -> sqlite3.Connection:
    global _conn
    with _lock:
        if _conn is None:
            _conn = connect()
            _conn.executescript(SCHEMA)
            _conn.commit()
        return _conn


def reset_connection():
    """Used by tests to switch DB path."""
    global _conn
    with _lock:
        if _conn is not None:
            _conn.close()
        _conn = None


@contextmanager
def tx():
    conn = get_conn()
    with _lock:
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise


def query(sql: str, params=()) -> list:
    with _lock:
        cur = get_conn().execute(sql, params)
        return [dict(r) for r in cur.fetchall()]


def query_one(sql: str, params=()):
    rows = query(sql, params)
    return rows[0] if rows else None


def execute(sql: str, params=()) -> int:
    with tx() as conn:
        cur = conn.execute(sql, params)
        return cur.lastrowid


def now() -> float:
    return time.time()


# ---------- settings helpers ----------
def get_setting(key: str, default=None):
    row = query_one("SELECT value FROM settings WHERE key=?", (key,))
    if not row:
        return default
    try:
        return json.loads(row["value"])
    except (ValueError, TypeError):
        return row["value"]


def set_setting(key: str, value) -> None:
    execute(
        "INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, json.dumps(value, ensure_ascii=False)),
    )


def add_notification(title: str, body: str, level: str = "info") -> int:
    return execute(
        "INSERT INTO notifications(title,body,level,created_at) VALUES(?,?,?,?)",
        (title, body, level, now()),
    )
