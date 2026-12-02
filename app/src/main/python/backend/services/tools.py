"""
Tool registry: every capability the AI agent can use. This is what connects
AI Chat / Voice to Search, Memory, Reminders, Files, Device control, Smart Home,
Email/SMS, Coding, Finance, etc.

Tools marked sensitive=True are NEVER executed directly by the AI. They create a
"pending action" that the user must approve in the app (Important Action Confirmation).
"""
import json
import time
from datetime import datetime

from .. import database as db
from . import (assistant, calc, coding, comms, device, documents, files, finance, media, memory, security,
               smarthome, android_native, web)

TOOLS = {}


def tool(name, description, args, sensitive=False):
    def deco(fn):
        TOOLS[name] = {"name": name, "description": description, "args": args, "fn": fn, "sensitive": sensitive}
        return fn
    return deco


def _ts(when):
    if isinstance(when, (int, float)):
        return float(when)
    dt = assistant.parse_when(str(when))
    if not dt:
        raise ValueError(f"সময় বুঝতে পারিনি: '{when}'. উদাহরণ: '10 মিনিট পরে', 'কাল সকাল ৮টায়', '2026-12-01 14:30'")
    return dt.timestamp()


def _fmt(ts):
    return datetime.fromtimestamp(ts).strftime("%d %b %Y, %I:%M %p")


# ---------------- Information ----------------
@tool("web_search", "Search the internet. Returns titles, links, snippets.", {"query": "str"})
def t_search(query):
    return web.search(query, 6)


@tool("read_url", "Open a web page or online PDF and return its readable text.", {"url": "str"})
def t_read(url):
    p = web.fetch_page(url, 8000)
    return {"title": p["title"], "url": p["url"], "text": p["text"]}


@tool("news", "Latest news headlines. query optional; lang 'bn' or 'en'.", {"query": "str?", "lang": "str?"})
def t_news(query="", lang="bn"):
    return web.news(query, lang, 8)


@tool("weather", "Current weather + 5 day forecast for a city.", {"city": "str"})
def t_weather(city="Dhaka"):
    return web.weather(city)


@tool("world_time", "Current time in a city/timezone.", {"city": "str"})
def t_time(city):
    return web.world_time(city)


@tool("currency_convert", "Convert currency with live rates.", {"amount": "float", "from": "str", "to": "str"})
def t_currency(amount, **kw):
    return web.currency(float(amount), kw.get("from", "USD"), kw.get("to", "BDT"))


@tool("wikipedia", "Short encyclopedia summary of a topic.", {"query": "str"})
def t_wiki(query):
    res = web.wikipedia_search(query, 1)
    if not res:
        return "কিছু পাওয়া যায়নি"
    lang = res[0]["source"].split(".")[0]
    return web.wikipedia_summary(res[0]["title"], lang)


@tool("image_search", "Find images on the internet.", {"query": "str"})
def t_img(query):
    return web.image_search(query, 6)


@tool("video_search", "Find YouTube videos.", {"query": "str"})
def t_vid(query):
    return web.video_search(query, 6)


# ---------------- Calculation ----------------
@tool("calculate", "Evaluate a math expression exactly (sqrt, sin, log, %, ^ supported).", {"expression": "str"})
def t_calc(expression):
    r = calc.calculate(expression)
    db.execute("INSERT INTO calc_history(expression,result,created_at) VALUES(?,?,?)", (expression, str(r), time.time()))
    return r


@tool("convert_unit", "Convert units (km, mi, kg, lb, c, f, acre, bigha, katha, gb ...).",
      {"value": "float", "from": "str", "to": "str"})
def t_unit(value, **kw):
    return calc.convert_unit(float(value), kw["from"], kw["to"])


# ---------------- Personal assistant ----------------
@tool("add_task", "Add a to-do task. priority 1=high 2=normal 3=low. due optional natural time. "
      "category 'routine' for daily routine.", {"title": "str", "priority": "int?", "due": "str?", "category": "str?"})
def t_add_task(title, priority=2, due=None, category="task"):
    tid = assistant.add_task(title, priority=priority, due_at=_ts(due) if due else None, category=category or "task")
    return {"id": tid, "saved": title}


@tool("list_tasks", "List tasks. status optional: todo/doing/done.", {"status": "str?"})
def t_list_tasks(status=None):
    return [{"id": t["id"], "title": t["title"], "status": t["status"], "priority": t["priority"],
             "due": _fmt(t["due_at"]) if t["due_at"] else None} for t in assistant.list_tasks(status)][:30]


@tool("complete_task", "Mark a task as done by id.", {"id": "int"})
def t_done(id):
    assistant.update_task(int(id), status="done")
    return "done"


@tool("add_reminder", "Create a reminder/notification. when = natural time (Bangla/English). "
      "repeat: none/daily/weekly/monthly/yearly. kind: reminder/birthday/special.",
      {"title": "str", "when": "str", "repeat": "str?", "kind": "str?"})
def t_rem(title, when, repeat="none", kind="reminder"):
    ts = _ts(when)
    rid = assistant.add_reminder(title, ts, repeat=repeat or "none", kind=kind or "reminder")
    return {"id": rid, "title": title, "at": _fmt(ts), "repeat": repeat}


@tool("list_reminders", "List active reminders.", {})
def t_list_rem():
    return [{"id": r["id"], "title": r["title"], "at": _fmt(r["remind_at"]), "repeat": r["repeat"]}
            for r in assistant.list_reminders(True)][:30]


@tool("set_alarm", "Set an alarm in the phone's Clock app. time like '06:30' or 'কাল সকাল ৬টা'.",
      {"time": "str", "label": "str?"})
def t_alarm(time, label="eLu JaRViS"):
    dt = assistant.parse_when(time)
    if not dt:
        raise ValueError("সময় বুঝতে পারিনি")
    return android_native.set_alarm(dt.hour, dt.minute, label)


@tool("add_note", "Save a personal note.", {"title": "str", "body": "str", "tags": "str?"})
def t_note(title, body, tags=""):
    return {"id": assistant.add_note(title, body, tags)}


@tool("search_notes", "Search personal notes.", {"query": "str"})
def t_notes(query):
    return [{"id": n["id"], "title": n["title"], "body": n["body"][:500]} for n in assistant.list_notes(query)][:10]


@tool("add_event", "Add a calendar event/meeting.", {"title": "str", "when": "str", "location": "str?",
                                                     "duration_minutes": "int?"})
def t_event(title, when, location="", duration_minutes=60):
    ts = _ts(when)
    eid = assistant.add_event(title, ts, ts + int(duration_minutes or 60) * 60, location)
    return {"id": eid, "at": _fmt(ts)}


@tool("list_events", "Upcoming calendar events.", {})
def t_events():
    return [{"title": e["title"], "at": _fmt(e["start_at"]), "location": e["location"]}
            for e in assistant.list_events()][:20]


@tool("daily_report", "Progress report of tasks, reminders, money. days=1 daily, 7 weekly.", {"days": "int?"})
def t_report(days=1):
    return assistant.report(int(days or 1))["text"]


# ---------------- Memory ----------------
@tool("save_memory", "Save a long-term fact/preference about the user. kind: fact/preference/profile.",
      {"content": "str", "kind": "str?"})
def t_mem(content, kind="fact"):
    return {"id": memory.add(content, kind or "fact")}


@tool("search_memory", "Search saved memories and past conversations.", {"query": "str"})
def t_mem_search(query):
    return {"memories": [m["content"] for m in memory.list_all(q=query, limit=10)],
            "past_messages": [m["content"][:300] for m in memory.search_conversations(query, 5)]}


# ---------------- Money ----------------
@tool("add_expense", "Record expense or income. kind expense/income.", {"amount": "float", "category": "str?",
                                                                         "note": "str?", "kind": "str?"})
def t_exp(amount, category="other", note="", kind="expense"):
    eid = finance.add(float(amount), kind or "expense", category or "other", note or "")
    s = finance.summary()
    return {"id": eid, "month_expense": s["expense"], "alert": s["alert"]}


@tool("finance_summary", "This month's income/expense/budget summary.", {})
def t_fin():
    return finance.summary()


# ---------------- Device ----------------
@tool("device_status", "Battery, wifi, storage, memory and internet status.", {})
def t_status():
    st = device.status()
    return {k: st.get(k) for k in ("online", "battery", "wifi", "memory", "storage", "device")}


@tool("open_app", "Open/launch an installed Android app by name (e.g. youtube, whatsapp).", {"name": "str"})
def t_open(name):
    return device.open_app(name)


@tool("open_url", "Open a website in the phone browser.", {"url": "str"})
def t_url(url):
    if not url.startswith("http"):
        url = "https://" + url
    android_native.open_url(url)
    return f"{url} খোলা হয়েছে"


@tool("open_settings", "Open an Android settings screen: wifi, bluetooth, display, sound, battery, apps, "
      "location, security, privacy.", {"panel": "str"})
def t_settings(panel="settings"):
    return android_native.open_settings(panel)


@tool("flashlight", "Turn the phone flashlight on/off.", {"on": "bool"})
def t_torch(on=True):
    android_native.torch(bool(on) if not isinstance(on, str) else on.lower() in ("true", "on", "1"))
    return "ঠিক আছে"


@tool("set_volume", "Set phone volume 0-15 for stream music/ring/alarm/notification.",
      {"level": "int", "stream": "str?"})
def t_vol(level, stream="music"):
    android_native.volume(stream or "music", int(level))
    return f"{stream} volume {level}"


@tool("notify", "Show a phone notification.", {"title": "str", "text": "str"})
def t_notify(title, text):
    android_native.notify(title, text)
    return "notification sent"


@tool("clipboard", "Read (no text) or write (with text) the phone clipboard.", {"text": "str?"})
def t_clip(text=None):
    if text:
        android_native.clipboard_set(text)
        return "copied"
    return android_native.clipboard_get()


# ---------------- Files ----------------
@tool("file_search", "Search files in phone storage by name.", {"query": "str"})
def t_fsearch(query):
    return [{"name": f["name"], "path": f["path"], "dir": f["dir"]} for f in files.search(query, limit=25)]


@tool("create_document", "Create a document file. type: pdf/docx/txt/md/xlsx/pptx. For xlsx content is "
      "CSV text; for pptx content is slides separated by blank lines (first line title, rest bullets).",
      {"type": "str", "title": "str", "content": "str"})
def t_doc(type, title, content):
    type = type.lower().strip(".")
    if type == "pdf":
        p = documents.create_pdf(title, content)
    elif type == "docx":
        p = documents.create_docx(title, content)
    elif type == "xlsx":
        import csv
        import io
        p = documents.create_xlsx(title, list(csv.reader(io.StringIO(content))))
    elif type == "pptx":
        slides = []
        for block in [b for b in content.split("\n\n") if b.strip()]:
            lines = [l.strip("-• ").strip() for l in block.strip().split("\n")]
            slides.append({"title": lines[0], "bullets": lines[1:]})
        p = documents.create_pptx(title, slides)
    else:
        p = documents.create_text(title, content, type if type in ("txt", "md", "html", "csv", "json") else "txt")
    return {"file": p.name, "download": f"/api/generated/{p.name}"}


@tool("organize_folder", "Sort files of a storage folder into Images/Videos/Documents... subfolders.",
      {"path": "str"}, sensitive=True)
def t_org(path):
    return files.organize(path)


# ---------------- Smart home ----------------
@tool("smart_home", "Control a registered smart device by name. action: on/off/toggle/status/set "
      "(value for set: brightness %, temperature).", {"device": "str", "action": "str", "value": "str?"})
def t_home(device, action, value=None):
    d = smarthome.find_by_name(device)
    if not d:
        names = ", ".join(x["name"] for x in smarthome.list_devices()) or "কোনো ডিভাইস যোগ করা হয়নি"
        raise ValueError(f"'{device}' ডিভাইস পাওয়া যায়নি। আছে: {names}")
    if d["kind"] == "lock" and action in ("off", "toggle"):
        aid = create_pending("smart_home", {"device": device, "action": action, "value": value},
                             f"দরজার লক '{d['name']}' খোলা")
        return {"pending_confirmation": aid, "message": "দরজা খোলার আগে ব্যবহারকারীর অনুমোদন প্রয়োজন"}
    return smarthome.control(d["id"], action, value)


# ---------------- Communication ----------------
@tool("read_sms", "Read latest SMS messages from inbox.", {"limit": "int?"})
def t_sms(limit=10):
    return [{"from": m.get("number"), "body": m.get("body"), "date": m.get("received")}
            for m in comms.sms_list(int(limit or 10))]


@tool("send_sms", "Send an SMS (requires user confirmation).", {"number": "str", "text": "str"}, sensitive=True)
def t_send_sms(number, text):
    return comms.sms_send(number, text)


@tool("search_contacts", "Find a phone contact by name/number.", {"query": "str"})
def t_contacts(query):
    return comms.contact_search(query)


@tool("phone_call", "Call a phone number (requires confirmation).", {"number": "str"}, sensitive=True)
def t_call(number):
    android_native.phone_call(number)
    return f"{number} নম্বরে কল করা হচ্ছে"


@tool("read_emails", "Read/search recent emails.", {"query": "str?", "limit": "int?"})
def t_emails(query=None, limit=8):
    return [{"from": m["from"], "subject": m["subject"], "date": m["date"], "body": m["body"][:800]}
            for m in comms.list_emails(query, int(limit or 8))]


@tool("send_email", "Send an email (requires confirmation).", {"to": "str", "subject": "str", "body": "str"},
      sensitive=True)
def t_send_email(to, subject, body):
    return comms.send_email(to, subject, body)


# ---------------- Creative / coding / security ----------------
@tool("generate_image", "Generate an AI image from an English description.", {"prompt": "str"})
def t_gen(prompt):
    p = media.generate_image(prompt)
    return {"image": f"/api/generated/{p.name}"}


@tool("run_code", "Run code in an isolated runtime and return output (runtime-dependent; standalone Android disables arbitrary execution). language: "
      "python/javascript/c/cpp/java/bash", {"language": "str", "code": "str"}, sensitive=True)
def t_run(language, code):
    return coding.run_code(code, language)


@tool("check_link", "Check if a URL looks like phishing/scam.", {"url": "str"})
def t_link(url):
    return security.check_link(url)


@tool("generate_password", "Generate a strong random password.", {"length": "int?"})
def t_pw(length=16):
    return security.generate_password(int(length or 16))


# ---------------- Pending actions (confirmation system) ----------------
def create_pending(tool_name, args, summary):
    aid = db.execute("INSERT INTO pending_actions(tool,args,summary,created_at) VALUES(?,?,?,?)",
                     (tool_name, json.dumps(args, ensure_ascii=False), summary, time.time()))
    db.add_notification("অনুমোদন প্রয়োজন", summary, "warning")
    return aid


def describe(tool_name, args):
    a = args or {}
    return {
        "send_sms": lambda: f"SMS পাঠানো → {a.get('number')}: \"{str(a.get('text', ''))[:80]}\"",
        "send_email": lambda: f"ইমেইল পাঠানো → {a.get('to')}: {a.get('subject')}",
        "phone_call": lambda: f"কল করা → {a.get('number')}",
        "run_code": lambda: f"{a.get('language')} কোড রান করা ({len(str(a.get('code', '')))} অক্ষর)",
        "organize_folder": lambda: f"ফোল্ডার সাজানো: {a.get('path')}",
    }.get(tool_name, lambda: f"{tool_name} {json.dumps(a, ensure_ascii=False)[:120]}")()


def execute(tool_name, args, confirmed=False):
    t = TOOLS.get(tool_name)
    if not t:
        raise ValueError(f"অজানা টুল: {tool_name}")
    if t["sensitive"] and not confirmed:
        aid = create_pending(tool_name, args, describe(tool_name, args))
        return {"pending_confirmation": aid, "message": "এই কাজের আগে ব্যবহারকারীর অনুমোদন প্রয়োজন। "
                                                        "অ্যাপে 'অনুমোদন' বাটন দেখানো হয়েছে।"}
    clean = {k: v for k, v in (args or {}).items() if v is not None}
    if tool_name in ("currency_convert", "convert_unit"):
        return t["fn"](**clean)
    return t["fn"](**clean)


def approve(aid, approve=True):
    row = db.query_one("SELECT * FROM pending_actions WHERE id=?", (aid,))
    if not row or row["status"] != "pending":
        raise ValueError("এই অনুরোধটি আর অপেক্ষমাণ নেই")
    if not approve:
        db.execute("UPDATE pending_actions SET status='rejected' WHERE id=?", (aid,))
        return {"status": "rejected"}
    args = json.loads(row["args"])
    try:
        if row["tool"] == "smart_home":
            d = smarthome.find_by_name(args["device"])
            result = smarthome.control(d["id"], args["action"], args.get("value"))
        else:
            result = execute(row["tool"], args, confirmed=True)
        db.execute("UPDATE pending_actions SET status='done', result=? WHERE id=?",
                   (json.dumps(result, ensure_ascii=False, default=str)[:4000], aid))
        return {"status": "done", "result": result}
    except Exception as e:
        db.execute("UPDATE pending_actions SET status='failed', result=? WHERE id=?", (str(e), aid))
        return {"status": "failed", "error": str(e)}


def catalog_text():
    lines = []
    for t in TOOLS.values():
        args = ", ".join(f"{k}:{v}" for k, v in t["args"].items())
        lines.append(f"- {t['name']}({args}): {t['description']}")
    return "\n".join(lines)
