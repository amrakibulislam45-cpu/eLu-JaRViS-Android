"""
Personal Assistant: tasks, daily routine, reminders (birthday / special day),
notes (with optional encryption), calendar events, daily & weekly reports,
plus a Bangla/English natural time parser ("১০ মিনিট পরে", "tomorrow 8am").
"""
import re
import time
from datetime import datetime, timedelta

from .. import config
from .. import database as db
from . import security

BN = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")


# ---------------- Natural time parsing ----------------
def parse_when(text: str, now: datetime = None):
    """Returns a datetime or None. Supports common Bangla & English phrases."""
    now = now or datetime.now()
    t = (text or "").lower().translate(BN).strip()
    if not t:
        return None
    # ISO / explicit "2026-12-01 14:30"
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})(?:[ t](\d{1,2}):(\d{2}))?", t)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        hh, mm = int(m.group(4) or 9), int(m.group(5) or 0)
        return datetime(y, mo, d, hh, mm)
    # relative: in 10 minutes / 10 মিনিট পরে / ২ ঘন্টা পর
    m = re.search(r"(\d+)\s*(second|sec|সেকেন্ড|minute|min|মিনিট|hour|hr|ঘন্টা|ঘণ্টা|day|দিন|week|সপ্তাহ)", t)
    if m and re.search(r"\b(in|after)\b|পর|পরে|later", t):
        n, unit = int(m.group(1)), m.group(2)
        delta = (timedelta(seconds=n) if unit in ("second", "sec", "সেকেন্ড") else
                 timedelta(minutes=n) if unit in ("minute", "min", "মিনিট") else
                 timedelta(hours=n) if unit in ("hour", "hr", "ঘন্টা", "ঘণ্টা") else
                 timedelta(days=n) if unit in ("day", "দিন") else timedelta(weeks=n))
        return now + delta
    day = now
    if re.search(r"day after tomorrow|পরশু", t):
        day = now + timedelta(days=2)
    elif re.search(r"tomorrow|আগামীকাল|কাল", t):
        day = now + timedelta(days=1)
    weekdays = {"monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4, "saturday": 5, "sunday": 6,
                "সোমবার": 0, "মঙ্গলবার": 1, "বুধবার": 2, "বৃহস্পতিবার": 3, "শুক্রবার": 4, "শনিবার": 5, "রবিবার": 6}
    for name, wd in weekdays.items():
        if name in t:
            diff = (wd - now.weekday()) % 7 or 7
            day = now + timedelta(days=diff)
    # time of day
    hh = mm = None
    m = re.search(r"(\d{1,2})[:.](\d{2})\s*(am|pm)?", t)
    if m:
        hh, mm = int(m.group(1)), int(m.group(2))
        if m.group(3) == "pm" and hh < 12:
            hh += 12
        if m.group(3) == "am" and hh == 12:
            hh = 0
    else:
        m = re.search(r"(\d{1,2})\s*(am|pm|টা|টায়|টার)", t)
        if m:
            hh, mm = int(m.group(1)), 0
            if m.group(2) == "pm" and hh < 12:
                hh += 12
            if m.group(2) == "am" and hh == 12:
                hh = 0
    if hh is not None:
        if re.search(r"বিকাল|বিকেল|সন্ধ্যা|রাত|evening|night|afternoon", t) and hh < 12:
            hh += 12 if not (re.search(r"রাত|night", t) and hh <= 4) else 0
        if re.search(r"দুপুর", t) and hh < 6:
            hh += 12
    elif re.search(r"সকাল|morning", t):
        hh, mm = 8, 0
    elif re.search(r"দুপুর|noon", t):
        hh, mm = 13, 0
    elif re.search(r"বিকাল|বিকেল|afternoon", t):
        hh, mm = 16, 0
    elif re.search(r"সন্ধ্যা|evening", t):
        hh, mm = 19, 0
    elif re.search(r"রাত|night|tonight", t):
        hh, mm = 21, 0
    if hh is None and day.date() == now.date():
        return None
    if hh is None:
        hh, mm = 9, 0
    if not (0 <= hh <= 23 and 0 <= (mm or 0) <= 59):
        return None
    result = day.replace(hour=hh, minute=mm or 0, second=0, microsecond=0)
    if result < now and day.date() == now.date():
        result += timedelta(days=1)
    return result


# ---------------- Tasks ----------------
def add_task(title, details="", priority=2, due_at=None, category="task"):
    return db.execute("INSERT INTO tasks(title,details,priority,due_at,category,created_at) VALUES(?,?,?,?,?,?)",
                      (title.strip(), details, int(priority), due_at, category, time.time()))


def list_tasks(status=None, category=None):
    sql, p = "SELECT * FROM tasks WHERE 1=1", []
    if status:
        sql += " AND status=?"
        p.append(status)
    if category:
        sql += " AND category=?"
        p.append(category)
    sql += " ORDER BY (status='done'), priority, COALESCE(due_at, 9e18), id DESC"
    return db.query(sql, p)


def update_task(tid, **fields):
    allowed = {"title", "details", "priority", "status", "progress", "due_at", "category"}
    sets = {k: v for k, v in fields.items() if k in allowed}
    if sets.get("status") == "done":
        sets["progress"] = 100
        sets["completed_at"] = time.time()
    if not sets:
        return
    cols = ", ".join(f"{k}=?" for k in sets)
    db.execute(f"UPDATE tasks SET {cols} WHERE id=?", (*sets.values(), tid))


def delete_task(tid):
    db.execute("DELETE FROM tasks WHERE id=?", (tid,))


def reset_routines():
    """Daily routine items become 'todo' again every new day (called by scheduler)."""
    db.execute("UPDATE tasks SET status='todo', progress=0, completed_at=NULL WHERE category='routine' AND status='done'")


# ---------------- Reminders ----------------
def add_reminder(title, remind_at, message="", repeat="none", kind="reminder", speak=True):
    return db.execute(
        "INSERT INTO reminders(title,message,remind_at,repeat,kind,speak,created_at) VALUES(?,?,?,?,?,?,?)",
        (title.strip(), message, float(remind_at), repeat, kind, 1 if speak else 0, time.time()))


def list_reminders(active_only=False):
    sql = "SELECT * FROM reminders"
    if active_only:
        sql += " WHERE active=1"
    return db.query(sql + " ORDER BY active DESC, remind_at")


def delete_reminder(rid):
    db.execute("DELETE FROM reminders WHERE id=?", (rid,))


def toggle_reminder(rid, active: bool):
    db.execute("UPDATE reminders SET active=? WHERE id=?", (1 if active else 0, rid))


def next_occurrence(ts: float, repeat: str) -> float:
    d = datetime.fromtimestamp(ts)
    now = datetime.now()
    while d <= now:
        if repeat == "daily":
            d += timedelta(days=1)
        elif repeat == "weekly":
            d += timedelta(weeks=1)
        elif repeat == "monthly":
            month = d.month % 12 + 1
            year = d.year + (1 if d.month == 12 else 0)
            day = min(d.day, 28)
            d = d.replace(year=year, month=month, day=day)
        elif repeat == "yearly":
            try:
                d = d.replace(year=d.year + 1)
            except ValueError:
                d = d.replace(year=d.year + 1, day=28)
        else:
            break
    return d.timestamp()


def due_reminders():
    return db.query("SELECT * FROM reminders WHERE active=1 AND remind_at<=?", (time.time(),))


def mark_fired(r):
    if r["repeat"] and r["repeat"] != "none":
        db.execute("UPDATE reminders SET remind_at=?, last_fired=? WHERE id=?",
                   (next_occurrence(r["remind_at"], r["repeat"]), time.time(), r["id"]))
    else:
        db.execute("UPDATE reminders SET active=0, last_fired=? WHERE id=?", (time.time(), r["id"]))


# ---------------- Notes ----------------
def add_note(title, body, tags="", encrypted=False):
    t = time.time()
    if encrypted:
        body = security.encrypt(body)
    return db.execute("INSERT INTO notes(title,body,tags,encrypted,created_at,updated_at) VALUES(?,?,?,?,?,?)",
                      (title, body, tags, 1 if encrypted else 0, t, t))


def list_notes(q=None):
    if q:
        rows = db.query("SELECT * FROM notes WHERE title LIKE ? OR (encrypted=0 AND body LIKE ?) OR tags LIKE ? "
                        "ORDER BY updated_at DESC", (f"%{q}%", f"%{q}%", f"%{q}%"))
    else:
        rows = db.query("SELECT * FROM notes ORDER BY updated_at DESC")
    for r in rows:
        if r["encrypted"]:
            try:
                r["body"] = security.decrypt(r["body"])
            except Exception:
                r["body"] = "[এনক্রিপ্টেড - পড়া যায়নি]"
    return rows


def update_note(nid, title, body, tags=""):
    row = db.query_one("SELECT encrypted FROM notes WHERE id=?", (nid,))
    if not row:
        raise ValueError("নোট পাওয়া যায়নি")
    if row["encrypted"]:
        body = security.encrypt(body)
    db.execute("UPDATE notes SET title=?, body=?, tags=?, updated_at=? WHERE id=?", (title, body, tags, time.time(), nid))


def delete_note(nid):
    db.execute("DELETE FROM notes WHERE id=?", (nid,))


# ---------------- Events / calendar ----------------
def add_event(title, start_at, end_at=None, location="", details=""):
    return db.execute("INSERT INTO events(title,start_at,end_at,location,details,created_at) VALUES(?,?,?,?,?,?)",
                      (title, float(start_at), end_at, location, details, time.time()))


def list_events(start=None, end=None):
    start = start or time.time() - 86400
    end = end or time.time() + 86400 * 60
    return db.query("SELECT * FROM events WHERE start_at BETWEEN ? AND ? ORDER BY start_at", (start, end))


def delete_event(eid):
    db.execute("DELETE FROM events WHERE id=?", (eid,))


def export_ics():
    """Standard .ics calendar file - can be imported into Google Calendar / any calendar app."""
    def fmt(ts):
        return datetime.utcfromtimestamp(ts).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//eLu JaRViS//EN"]
    for e in db.query("SELECT * FROM events ORDER BY start_at"):
        lines += ["BEGIN:VEVENT", f"UID:jarvis-event-{e['id']}@local", f"DTSTAMP:{fmt(time.time())}",
                  f"DTSTART:{fmt(e['start_at'])}", f"DTEND:{fmt(e['end_at'] or e['start_at'] + 3600)}",
                  f"SUMMARY:{e['title']}", f"LOCATION:{e['location'] or ''}",
                  f"DESCRIPTION:{(e['details'] or '').replace(chr(10), ' ')}", "END:VEVENT"]
    for r in db.query("SELECT * FROM reminders WHERE active=1"):
        rr = {"daily": "DAILY", "weekly": "WEEKLY", "monthly": "MONTHLY", "yearly": "YEARLY"}.get(r["repeat"])
        lines += ["BEGIN:VEVENT", f"UID:jarvis-rem-{r['id']}@local", f"DTSTAMP:{fmt(time.time())}",
                  f"DTSTART:{fmt(r['remind_at'])}", f"SUMMARY:{r['title']}"]
        if rr:
            lines.append(f"RRULE:FREQ={rr}")
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    out = config.GENERATED_DIR / "jarvis_calendar.ics"
    out.write_text("\r\n".join(lines), encoding="utf-8")
    return out


# ---------------- Reports ----------------
def report(days: int = 1) -> dict:
    since = time.time() - days * 86400
    tasks = db.query("SELECT * FROM tasks")
    done = [t for t in tasks if t["status"] == "done" and (t["completed_at"] or 0) >= since]
    pending = [t for t in tasks if t["status"] != "done"]
    overdue = [t for t in pending if t["due_at"] and t["due_at"] < time.time()]
    upcoming_rem = db.query("SELECT * FROM reminders WHERE active=1 AND remind_at BETWEEN ? AND ? ORDER BY remind_at",
                            (time.time(), time.time() + days * 86400))
    events = list_events(time.time(), time.time() + days * 86400)
    exp = db.query("SELECT kind, SUM(amount) s FROM expenses WHERE spent_at>=? GROUP BY kind", (since,))
    money = {r["kind"]: r["s"] for r in exp}
    msgs = db.query_one("SELECT COUNT(*) c FROM messages WHERE created_at>=? AND role='user'", (since,))["c"]
    total = len(done) + len(pending)
    lines = [
        f"{'দৈনিক' if days == 1 else 'সাপ্তাহিক' if days == 7 else f'{days} দিনের'} রিপোর্ট - {datetime.now():%d %b %Y}",
        f"সম্পন্ন কাজ: {len(done)}",
        f"বাকি কাজ: {len(pending)} (মেয়াদোত্তীর্ণ: {len(overdue)})",
        f"অগ্রগতি: {int(len(done) / total * 100) if total else 0}%",
        f"আসন্ন রিমাইন্ডার: {len(upcoming_rem)} | ইভেন্ট: {len(events)}",
        f"খরচ: {money.get('expense', 0) or 0:.0f} | আয়: {money.get('income', 0) or 0:.0f}",
        f"JARVIS-কে প্রশ্ন: {msgs}",
    ]
    if pending:
        top = sorted(pending, key=lambda t: (t["priority"], t["due_at"] or 9e18))[:5]
        lines.append("গুরুত্বপূর্ণ বাকি কাজ: " + "; ".join(t["title"] for t in top))
    return {"days": days, "done": len(done), "pending": len(pending), "overdue": len(overdue),
            "upcoming_reminders": upcoming_rem, "events": events, "money": money,
            "messages": msgs, "text": "\n".join(lines),
            "pending_tasks": sorted(pending, key=lambda t: (t["priority"], t["due_at"] or 9e18))[:10]}
