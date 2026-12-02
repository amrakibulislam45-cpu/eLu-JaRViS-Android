"""
Memory & personalization.
- Long-term memory: facts/preferences/profile saved in SQLite (user controlled).
- Short-term context: last N messages of the current conversation.
- Relevant memories are retrieved by keyword overlap and given to the AI.
"""
import json
import re
import time

from .. import config
from .. import database as db

STOP = set("""a an the is are was were am i you he she it we they me my your to of in on at for and or but
with this that be do does did what which who whom how why when where not no yes please
আমি আমার তুমি তোমার আপনি আপনার সে তার এই সেই এটা ওটা কি কী কে কেন কিভাবে কোথায় কখন এবং ও বা
না হ্যাঁ হয় হবে ছিল আছে করো করুন করে দিয়ে থেকে জন্য সাথে একটি এক""".split())


def _tokens(text: str):
    words = re.findall(r"[\w\u0980-\u09FF]+", (text or "").lower())
    return {w for w in words if len(w) > 1 and w not in STOP}


def add(content: str, kind: str = "fact", tags: str = "", importance: int = 1) -> int:
    content = content.strip()
    if not content:
        raise ValueError("খালি মেমোরি সংরক্ষণ করা যাবে না")
    if db.get_setting("memory_enabled", True) is False:
        raise ValueError("মেমোরি সংরক্ষণ বন্ধ আছে (Settings থেকে চালু করুন)")
    existing = db.query_one("SELECT id FROM memories WHERE lower(content)=lower(?)", (content,))
    if existing:
        db.execute("UPDATE memories SET updated_at=? WHERE id=?", (time.time(), existing["id"]))
        return existing["id"]
    t = time.time()
    return db.execute("INSERT INTO memories(kind,content,tags,importance,created_at,updated_at) VALUES(?,?,?,?,?,?)",
                      (kind, content, tags, importance, t, t))


def update(mid: int, content: str = None, kind: str = None, tags: str = None, importance: int = None):
    row = db.query_one("SELECT * FROM memories WHERE id=?", (mid,))
    if not row:
        raise ValueError("মেমোরি পাওয়া যায়নি")
    db.execute("UPDATE memories SET content=?, kind=?, tags=?, importance=?, updated_at=? WHERE id=?",
               (content if content is not None else row["content"], kind or row["kind"],
                tags if tags is not None else row["tags"],
                importance if importance is not None else row["importance"], time.time(), mid))


def delete(mid: int):
    db.execute("DELETE FROM memories WHERE id=?", (mid,))


def list_all(kind: str = None, q: str = None, limit: int = 500):
    sql, params = "SELECT * FROM memories WHERE 1=1", []
    if kind:
        sql += " AND kind=?"
        params.append(kind)
    if q:
        sql += " AND (content LIKE ? OR tags LIKE ?)"
        params += [f"%{q}%", f"%{q}%"]
    sql += " ORDER BY importance DESC, updated_at DESC LIMIT ?"
    params.append(limit)
    return db.query(sql, params)


def relevant(text: str, limit: int = 8):
    """Returns memories that share keywords with the text + all profile/preferences (always useful)."""
    q = _tokens(text)
    rows = db.query("SELECT * FROM memories ORDER BY updated_at DESC LIMIT 1000")
    scored = []
    for r in rows:
        overlap = len(q & _tokens(r["content"] + " " + (r["tags"] or "")))
        bonus = 2 if r["kind"] in ("profile", "preference") else 0
        s = overlap * 3 + bonus + r["importance"] * 0.5
        if overlap or bonus:
            scored.append((s, r))
    scored.sort(key=lambda x: -x[0])
    return [r for _, r in scored[:limit]]


def search_conversations(q: str, limit: int = 30):
    return db.query(
        "SELECT m.id, m.conversation_id, m.role, m.content, m.created_at, c.title FROM messages m "
        "JOIN conversations c ON c.id=m.conversation_id WHERE m.content LIKE ? ORDER BY m.id DESC LIMIT ?",
        (f"%{q}%", limit))


def export_json():
    data = {"memories": list_all(limit=100000), "profile": db.get_setting("profile", {})}
    out = config.GENERATED_DIR / f"jarvis_memory_{time.strftime('%Y%m%d_%H%M%S')}.json"
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


REMEMBER_PATTERNS = [
    r"^(?:please\s+)?remember(?:\s+that)?\s+(.+)$",
    r"^মনে\s*রাখ(?:ো|বে|বেন|ুন)\s*(?:যে)?\s*(.+)$",
    r"^(.+?)\s+মনে\s*রাখ(?:ো|বে|বেন|ুন)[।.!]?$",
]


def extract_remember(text: str):
    t = text.strip()
    for p in REMEMBER_PATTERNS:
        m = re.match(p, t, re.I)
        if m:
            return m.group(1).strip(" ।.")
    return None


# ---------------- Conversations ----------------
def new_conversation(title: str = "নতুন কথোপকথন", mode: str = "chat") -> int:
    t = time.time()
    return db.execute("INSERT INTO conversations(title,mode,created_at,updated_at) VALUES(?,?,?,?)",
                      (title[:80], mode, t, t))


def add_message(cid: int, role: str, content: str, meta: dict = None) -> int:
    t = time.time()
    db.execute("UPDATE conversations SET updated_at=? WHERE id=?", (t, cid))
    return db.execute("INSERT INTO messages(conversation_id,role,content,meta,created_at) VALUES(?,?,?,?,?)",
                      (cid, role, content, json.dumps(meta or {}, ensure_ascii=False), t))


def history(cid: int, limit: int = 20):
    rows = db.query("SELECT role, content FROM messages WHERE conversation_id=? ORDER BY id DESC LIMIT ?",
                    (cid, limit))
    return list(reversed(rows))


def conversations(limit: int = 100, q: str = None):
    if q:
        return db.query(
            "SELECT DISTINCT c.* FROM conversations c LEFT JOIN messages m ON m.conversation_id=c.id "
            "WHERE c.title LIKE ? OR m.content LIKE ? ORDER BY c.updated_at DESC LIMIT ?", (f"%{q}%", f"%{q}%", limit))
    return db.query("SELECT c.*, (SELECT COUNT(*) FROM messages WHERE conversation_id=c.id) AS count "
                    "FROM conversations c ORDER BY updated_at DESC LIMIT ?", (limit,))


def conversation_messages(cid: int):
    rows = db.query("SELECT * FROM messages WHERE conversation_id=? ORDER BY id", (cid,))
    for r in rows:
        try:
            r["meta"] = json.loads(r["meta"] or "{}")
        except ValueError:
            r["meta"] = {}
    return rows


def delete_conversation(cid: int):
    db.execute("DELETE FROM messages WHERE conversation_id=?", (cid,))
    db.execute("DELETE FROM conversations WHERE id=?", (cid,))
