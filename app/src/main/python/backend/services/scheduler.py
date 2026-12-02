"""
Background scheduler + Automation engine.

Runs inside the server process (a daemon thread). Every 20 seconds it:
  - fires due reminders (phone notification + voice + vibration + in-app alert)
  - runs enabled automations (daily time / interval / battery below X%)
  - resets daily routine items after midnight

Android note: the app uses an embedded foreground service. Battery optimization and OEM process management may still pause background work.
"""
import json
import logging
import threading
import time
from datetime import datetime

from .. import database as db
from . import agent, assistant, files, smarthome, android_native

log = logging.getLogger("jarvis.scheduler")
TICK = 20
_thread = None
_stop = threading.Event()
state = {"running": False, "last_tick": None, "fired": 0}


def alert(title: str, body: str, speak: bool = False, level: str = "info"):
    """Unified alert: in-app notification + Android notification + optional voice."""
    db.add_notification(title, body, level)
    if android_native.available("notify"):
        try:
            android_native.notify(title, body, nid=str(int(time.time()) % 100000))
            android_native.vibrate(500)
            if speak:
                android_native.speak(f"{title}. {body}")
        except android_native.AndroidBridgeError as e:
            log.warning("Android notification bridge failed: %s", e)


def fire_reminders():
    for r in assistant.due_reminders():
        icon = {"birthday": "জন্মদিন", "special": "বিশেষ দিন"}.get(r["kind"], "রিমাইন্ডার")
        alert(f"{icon}: {r['title']}", r["message"] or datetime.fromtimestamp(r["remind_at"]).strftime("%I:%M %p"),
              speak=bool(r["speak"]), level="warning")
        assistant.mark_fired(r)
        state["fired"] += 1


# ---------------- Automations ----------------
def _should_run(a, now: datetime, battery_pct):
    last = a["last_run"] or 0
    tt, tv = a["trigger_type"], a["trigger_value"]
    if tt == "daily":
        try:
            hh, mm = map(int, tv.split(":"))
        except ValueError:
            return False
        target = now.replace(hour=hh, minute=mm, second=0, microsecond=0).timestamp()
        return now.timestamp() >= target and last < target
    if tt == "interval":
        try:
            return now.timestamp() - last >= max(1, float(tv)) * 60
        except ValueError:
            return False
    if tt == "battery_below":
        if battery_pct is None:
            return False
        try:
            return battery_pct < float(tv) and now.timestamp() - last > 3600
        except ValueError:
            return False
    return False


def run_action(a):
    at, av = a["action_type"], a["action_value"] or ""
    if at == "notify":
        alert(a["name"], av or a["name"])
        return "notification sent"
    if at == "speak":
        android_native.speak(av)
        return "spoken"
    if at == "ai_prompt":
        res = agent.run(av, mode="automation")
        alert(a["name"], res["reply"][:500])
        return res["reply"][:1000]
    if at == "daily_report":
        days = int(av or 1)
        text = assistant.report(days)["text"]
        alert("দৈনিক রিপোর্ট" if days == 1 else "সাপ্তাহিক রিপোর্ট", text)
        return text
    if at == "organize_folder":
        r = files.organize(av or "Download")
        return f"{r['moved']} files organized"
    if at == "device":
        cfg = json.loads(av or "{}")
        r = smarthome.control(int(cfg["device_id"]), cfg.get("action", "toggle"), cfg.get("value"))
        return f"{r['device']} -> {r['state']}"
    if at == "device_check":
        bad = [d for d in smarthome.check_all() if not d["ok"]]
        if bad:
            alert("ডিভাইস সতর্কতা", ", ".join(f"{d['name']}: অপ্রাপ্য" for d in bad), level="danger")
        return f"{len(bad)} unreachable"
    if at == "webhook":
        import requests
        r = requests.get(av, timeout=15)
        return f"HTTP {r.status_code}"
    raise ValueError(f"অজানা action: {at}")


def run_automation(a):
    try:
        result, ok = run_action(a), 1
    except Exception as e:
        result, ok = f"ERROR: {e}", 0
        alert("অটোমেশন ব্যর্থ", f"{a['name']}: {e}", level="danger")
    db.execute("UPDATE automations SET last_run=?, last_result=? WHERE id=?", (time.time(), str(result)[:1000], a["id"]))
    db.execute("INSERT INTO automation_logs(automation_id,ok,result,created_at) VALUES(?,?,?,?)",
               (a["id"], ok, str(result)[:2000], time.time()))
    return ok, result


def run_automations():
    autos = db.query("SELECT * FROM automations WHERE enabled=1")
    if not autos:
        return
    battery_pct = None
    if any(a["trigger_type"] == "battery_below" for a in autos) and android_native.available():
        try:
            battery_pct = android_native.battery().get("percentage")
        except android_native.AndroidBridgeError:
            pass
    now = datetime.now()
    for a in autos:
        if _should_run(a, now, battery_pct):
            run_automation(a)


def daily_housekeeping():
    today = datetime.now().strftime("%Y-%m-%d")
    if db.get_setting("last_routine_reset") != today:
        assistant.reset_routines()
        db.set_setting("last_routine_reset", today)


def tick():
    state["last_tick"] = time.time()
    for fn in (fire_reminders, run_automations, daily_housekeeping):
        try:
            fn()
        except Exception as e:
            log.exception("scheduler step %s failed: %s", fn.__name__, e)


def _loop():
    state["running"] = True
    while not _stop.is_set():
        tick()
        _stop.wait(TICK)
    state["running"] = False


def start():
    global _thread
    if _thread and _thread.is_alive():
        return
    _stop.clear()
    _thread = threading.Thread(target=_loop, name="jarvis-scheduler", daemon=True)
    _thread.start()


def stop():
    _stop.set()
