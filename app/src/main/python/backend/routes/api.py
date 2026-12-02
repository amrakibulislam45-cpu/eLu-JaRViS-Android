"""
REST API used by the eLu JaRViS web interface. All routes (except auth/setup/health)
require login. Everything returns JSON: {"ok": true, ...} or {"ok": false, "error": "..."}.
"""
import base64
import json
import os
import re
import time
from pathlib import Path

from flask import Blueprint, jsonify, request, send_from_directory, session
from werkzeug.utils import secure_filename

from .. import auth, config
from .. import database as db
from ..services import (agent, assistant, calc, coding, comms, device, documents, education, files, finance, llm,
                        media, memory, scheduler, security, smarthome, android_native, tools, web, voice, secret_store)

bp = Blueprint("api", __name__, url_prefix="/api")

KNOWN_ERRORS = (ValueError, KeyError, llm.LLMError, web.WebError, android_native.AndroidBridgeError, files.FileError,
                documents.DocError, media.MediaError, smarthome.DeviceError, comms.CommsError, coding.CodeError,
                calc.CalcError, security.SecurityError, PermissionError, FileNotFoundError)


def ok(**data):
    return jsonify({"ok": True, **data})


@bp.errorhandler(Exception)
def handle_error(e):
    from werkzeug.exceptions import HTTPException
    if isinstance(e, HTTPException):
        return jsonify({"ok": False, "error": e.description}), e.code
    code = 400 if isinstance(e, KNOWN_ERRORS) else 500
    if code == 500:
        import logging
        logging.getLogger("jarvis").exception("API error")
    return jsonify({"ok": False, "error": str(e) or e.__class__.__name__}), code


def body():
    return request.get_json(silent=True) or request.form.to_dict() or {}


def save_upload(field="file") -> Path:
    f = request.files.get(field)
    if not f or not f.filename:
        raise ValueError("কোনো ফাইল পাঠানো হয়নি")
    name = secure_filename(f.filename) or f"upload_{int(time.time())}"
    path = config.UPLOAD_DIR / f"{int(time.time() * 1000)}_{name}"
    f.save(path)
    return path


# ============ Auth ============
@bp.get("/health")
def health():
    return ok(app=config.APP_NAME, version=config.APP_VERSION, setup_needed=not auth.has_owner(),
              logged_in=bool(session.get("uid")))


@bp.post("/auth/setup")
def setup():
    b = body()
    auth.create_owner(b.get("username", ""), b.get("password", ""))
    if b.get("name"):
        db.set_setting("profile", {"name": b["name"], "call_me": b.get("call_me") or b["name"]})
    success, msg = auth.login(b.get("username", ""), b.get("password", ""))
    if not success:
        return jsonify({"ok": False, "error": msg}), 401
    return ok(message="সেটআপ সম্পন্ন", username=session["username"])


@bp.post("/auth/login")
def login():
    b = body()
    success, msg = auth.login(b.get("username", ""), b.get("password", ""))
    if not success:
        return jsonify({"ok": False, "error": msg}), 401
    return ok(username=session["username"])


@bp.post("/auth/logout")
def logout():
    session.clear()
    return ok()


@bp.post("/auth/password")
@auth.login_required
def change_pw():
    b = body()
    auth.change_password(b.get("old", ""), b.get("new", ""))
    return ok(message="পিন পরিবর্তন হয়েছে")


# ============ Chat / Voice ============
@bp.post("/chat")
@auth.login_required
def chat():
    b = request.get_json(silent=True)
    images = []
    if b is None:  # multipart with image
        b = request.form.to_dict()
        for f in request.files.getlist("images"):
            images.append((f.mimetype or "image/jpeg", base64.b64encode(f.read()).decode()))
    for img in (b.get("images") or []) if isinstance(b.get("images"), list) else []:
        m = re.match(r"data:([\w/+.-]+);base64,(.*)", img, re.S)
        if m:
            images.append((m.group(1), m.group(2)))
    text = (b.get("message") or "").strip()
    if not text and not images:
        raise ValueError("বার্তা খালি")
    cid = b.get("conversation_id")
    res = agent.run(text or "এই ছবিটি বিশ্লেষণ করুন", int(cid) if cid else None, images or None,
                    use_tools=str(b.get("tools", "1")) not in ("0", "false"), mode=b.get("mode", "chat"))
    return ok(**res)


@bp.post("/voice/stt")
@auth.login_required
def voice_stt():
    """Speech-to-text: uploaded audio -> Whisper/Gemini, or no file -> Android speech recognizer."""
    if "file" in request.files:
        preferences = db.get_setting("voice_preferences", voice.DEFAULT_SETTINGS)
        stored_mode = str(preferences.get("mode", "AUTO")).upper()
        if (not preferences.get("allow_cloud_audio", False) or
                stored_mode in ("LOCAL_ONLY", "LOW_POWER", "DATA_SAVER")):
            raise ValueError("এই mode-এ cloud audio processing অনুমোদিত নয়। Voice Settings-এ mode ও explicit permission পরীক্ষা করুন।")
        p = save_upload()
        try:
            result = llm.transcribe(p.read_bytes(), p.name, request.form.get("language") or None)
            return ok(text=result, engine="cloud", processing="cloud")
        finally:
            try: p.unlink(missing_ok=True)
            except OSError: pass
    return ok(text=android_native.speech_to_text(), engine="android")


@bp.post("/voice/tts")
@auth.login_required
def voice_tts():
    b = body()
    android_native.speak(b.get("text", ""), b.get("lang") or None, float(b.get("rate", 1.0)), float(b.get("pitch", 1.0)))
    return ok(engine="android_native_tts", processing="local")


@bp.post("/voice/stop")
@auth.login_required
def voice_stop():
    return ok(result=android_native.stop_speaking())


@bp.get("/voice/settings")
@auth.login_required
def voice_settings_get():
    preferences = db.get_setting("voice_preferences", voice.DEFAULT_SETTINGS)
    return ok(preferences=voice.validate_settings(preferences, {}))


@bp.post("/voice/settings")
@auth.login_required
def voice_settings_save():
    b = body()
    incoming = b.get("preferences", b)
    preferences = voice.validate_settings(db.get_setting("voice_preferences", voice.DEFAULT_SETTINGS), incoming)
    db.set_setting("voice_preferences", preferences)
    return ok(preferences=preferences)


@bp.post("/voice/route")
@auth.login_required
def voice_route():
    b = body()
    task = str(b.get("task", "")).lower()
    if task not in ("stt", "tts"):
        raise ValueError("Voice task অবশ্যই stt অথবা tts হতে হবে")
    stored = db.get_setting("voice_preferences", voice.DEFAULT_SETTINGS)
    preferences = voice.validate_settings(stored, b.get("preferences", {}))
    decision = voice.choose_engine(
        task, preferences, b.get("capabilities", {}),
        network_available=bool(b.get("network_available", True)),
        battery_percent=b.get("battery_percent"),
    )
    return ok(decision=decision)


@bp.post("/voice/state")
@auth.login_required
def voice_state_update():
    b = body()
    snapshot = voice.STATE_MACHINE.transition(b.get("state", ""), b.get("reason", ""))
    return ok(**snapshot)


@bp.get("/voice/status")
@auth.login_required
def voice_status():
    return ok(state=voice.STATE_MACHINE.snapshot(),
              preferences=voice.validate_settings(db.get_setting("voice_preferences", voice.DEFAULT_SETTINGS), {}))


@bp.get("/conversations")
@auth.login_required
def conversations():
    return ok(items=memory.conversations(q=request.args.get("q")))


@bp.get("/conversations/<int:cid>")
@auth.login_required
def conversation(cid):
    return ok(messages=memory.conversation_messages(cid))


@bp.delete("/conversations/<int:cid>")
@auth.login_required
def conversation_delete(cid):
    memory.delete_conversation(cid)
    return ok()


@bp.post("/conversations/<int:cid>/summary")
@auth.login_required
def conversation_summary(cid):
    msgs = memory.conversation_messages(cid)
    text = "\n".join(f"{m['role']}: {m['content']}" for m in msgs)
    return ok(summary=agent.summarize_text(text, "bullet"))


@bp.get("/pending")
@auth.login_required
def pending():
    return ok(items=db.query("SELECT * FROM pending_actions WHERE status='pending' ORDER BY id DESC"))


@bp.post("/pending/<int:aid>")
@auth.login_required
def pending_decide(aid):
    return ok(**tools.approve(aid, bool(body().get("approve", True))))


@bp.post("/tools/<name>")
@auth.login_required
def tool_direct(name):
    """Direct tool call from UI quick actions (sensitive tools still need confirmation)."""
    return ok(result=tools.execute(name, body()))


# ============ Dashboard / status ============
@bp.get("/status")
@auth.login_required
def status():
    st = device.status(full=request.args.get("full", "1") == "1")
    st["ai"] = llm.status()
    st["scheduler"] = scheduler.state
    st["unread"] = db.query_one("SELECT COUNT(*) c FROM notifications WHERE seen=0")["c"]
    st["pending"] = db.query_one("SELECT COUNT(*) c FROM pending_actions WHERE status='pending'")["c"]
    return ok(status=st)


@bp.get("/diagnostics")
@auth.login_required
def diagnostics():
    return ok(**device.diagnostics())


@bp.get("/notifications")
@auth.login_required
def notifications():
    return ok(items=db.query("SELECT * FROM notifications ORDER BY id DESC LIMIT 60"))


@bp.post("/notifications/seen")
@auth.login_required
def notifications_seen():
    db.execute("UPDATE notifications SET seen=1")
    return ok()


@bp.delete("/notifications")
@auth.login_required
def notifications_clear():
    db.execute("DELETE FROM notifications")
    return ok()


# ============ Search / Research ============
@bp.get("/search")
@auth.login_required
def search():
    q, kind = request.args.get("q", ""), request.args.get("type", "web")
    fn = {"web": lambda: web.search(q, 10), "news": lambda: web.news(q, request.args.get("lang", "bn"), 15),
          "images": lambda: web.image_search(q, 18), "videos": lambda: web.video_search(q, 12),
          "wiki": lambda: web.wikipedia_search(q, 8)}.get(kind)
    if not fn:
        raise ValueError("অজানা সার্চ টাইপ")
    return ok(results=fn())


@bp.post("/search/answer")
@auth.login_required
def search_answer():
    """AI answer grounded on live search results with citations."""
    q = body().get("q", "")
    results = web.search(q, 6)
    ctx = "\n".join(f"[{i + 1}] {r['title']} - {r['snippet']} ({r['url']})" for i, r in enumerate(results))
    answer = llm.ask(f"প্রশ্ন: {q}\n\nসার্চ ফলাফল:\n{ctx}\n\nশুধু এই ফলাফলের ভিত্তিতে উত্তর দিন, প্রতিটি তথ্যের পরে [n] "
                     "উৎস নম্বর দিন। একাধিক উৎসে ভিন্ন তথ্য থাকলে উল্লেখ করুন। ব্যবহারকারীর ভাষায় উত্তর দিন।")
    return ok(answer=answer, sources=results)


@bp.post("/web/read")
@auth.login_required
def web_read():
    b = body()
    page = web.fetch_page(b.get("url", ""))
    out = {"page": page}
    if b.get("summarize"):
        out["summary"] = agent.summarize_text(page["text"], b.get("style", "bullet"))
    if b.get("question"):
        out["answer"] = llm.ask(f"ওয়েবপেজ ({page['url']}):\n{page['text'][:12000]}\n\nপ্রশ্ন: {b['question']}")
    return ok(**out)


@bp.post("/research")
@auth.login_required
def research():
    b = body()
    return ok(**agent.research(b.get("topic", ""), int(b.get("depth", 4)), b.get("format", "md")))


@bp.get("/weather")
@auth.login_required
def weather():
    city = request.args.get("city") or (db.get_setting("profile", {}) or {}).get("city") or config.DEFAULT_CITY
    return ok(weather=web.weather(city))


@bp.get("/worldtime")
@auth.login_required
def worldtime():
    return ok(time=web.world_time(request.args.get("city", "Dhaka")))


# ============ Personal assistant ============
@bp.get("/tasks")
@auth.login_required
def tasks():
    return ok(items=assistant.list_tasks(request.args.get("status"), request.args.get("category")))


@bp.post("/tasks")
@auth.login_required
def task_add():
    b = body()
    due = assistant.parse_when(b["due"]).timestamp() if b.get("due") and assistant.parse_when(b["due"]) else None
    return ok(id=assistant.add_task(b["title"], b.get("details", ""), int(b.get("priority", 2)), due,
                                    b.get("category", "task")))


@bp.patch("/tasks/<int:tid>")
@auth.login_required
def task_update(tid):
    assistant.update_task(tid, **body())
    return ok()


@bp.delete("/tasks/<int:tid>")
@auth.login_required
def task_delete(tid):
    assistant.delete_task(tid)
    return ok()


@bp.post("/tasks/plan")
@auth.login_required
def task_plan():
    """AI planning: prioritizes pending tasks into a time-blocked day plan."""
    pend = assistant.list_tasks("todo") + assistant.list_tasks("doing")
    goal = body().get("goal", "")
    txt = "\n".join(f"- [{t['priority']}] {t['title']}" for t in pend) or "(কোনো কাজ নেই)"
    return ok(plan=llm.ask(f"আমার বাকি কাজ (priority 1=high):\n{txt}\n\nলক্ষ্য/অতিরিক্ত তথ্য: {goal}\n\n"
                           "আজকের জন্য সময়ভিত্তিক বাস্তবসম্মত পরিকল্পনা, অগ্রাধিকার এবং সময় ব্যবস্থাপনার টিপস দিন।"))


@bp.get("/reminders")
@auth.login_required
def reminders():
    return ok(items=assistant.list_reminders())


@bp.post("/reminders")
@auth.login_required
def reminder_add():
    b = body()
    when = b.get("remind_at")
    if not when:
        dt = assistant.parse_when(b.get("when", ""))
        if not dt:
            raise ValueError("সময় বুঝতে পারিনি")
        when = dt.timestamp()
    return ok(id=assistant.add_reminder(b["title"], float(when), b.get("message", ""), b.get("repeat", "none"),
                                        b.get("kind", "reminder"), b.get("speak", True)))


@bp.patch("/reminders/<int:rid>")
@auth.login_required
def reminder_toggle(rid):
    assistant.toggle_reminder(rid, bool(body().get("active", True)))
    return ok()


@bp.delete("/reminders/<int:rid>")
@auth.login_required
def reminder_delete(rid):
    assistant.delete_reminder(rid)
    return ok()


@bp.post("/alarm")
@auth.login_required
def alarm():
    b = body()
    return ok(message=android_native.set_alarm(int(b["hour"]), int(b["minute"]), b.get("label", "eLu JaRViS")))


@bp.get("/notes")
@auth.login_required
def notes():
    return ok(items=assistant.list_notes(request.args.get("q")))


@bp.post("/notes")
@auth.login_required
def note_add():
    b = body()
    return ok(id=assistant.add_note(b.get("title", ""), b.get("body", ""), b.get("tags", ""),
                                    bool(b.get("encrypted"))))


@bp.put("/notes/<int:nid>")
@auth.login_required
def note_update(nid):
    b = body()
    assistant.update_note(nid, b.get("title", ""), b.get("body", ""), b.get("tags", ""))
    return ok()


@bp.delete("/notes/<int:nid>")
@auth.login_required
def note_delete(nid):
    assistant.delete_note(nid)
    return ok()


@bp.get("/events")
@auth.login_required
def events():
    return ok(items=assistant.list_events())


@bp.post("/events")
@auth.login_required
def event_add():
    b = body()
    dt = assistant.parse_when(b.get("when", ""))
    if not dt:
        raise ValueError("সময় বুঝতে পারিনি")
    ts = dt.timestamp()
    return ok(id=assistant.add_event(b["title"], ts, ts + int(b.get("duration", 60)) * 60, b.get("location", ""),
                                     b.get("details", "")))


@bp.delete("/events/<int:eid>")
@auth.login_required
def event_delete(eid):
    assistant.delete_event(eid)
    return ok()


@bp.get("/events/ics")
@auth.login_required
def events_ics():
    p = assistant.export_ics()
    return ok(file=f"/api/generated/{p.name}")


@bp.get("/report")
@auth.login_required
def report():
    return ok(report=assistant.report(int(request.args.get("days", 1))))


@bp.post("/parse-time")
@auth.login_required
def parse_time():
    dt = assistant.parse_when(body().get("text", ""))
    return ok(timestamp=dt.timestamp() if dt else None, human=dt.strftime("%d %b %Y %I:%M %p") if dt else None)


# ============ Memory ============
@bp.get("/memory")
@auth.login_required
def memories():
    return ok(items=memory.list_all(request.args.get("kind"), request.args.get("q")),
              enabled=db.get_setting("memory_enabled", True))


@bp.post("/memory")
@auth.login_required
def memory_add():
    b = body()
    return ok(id=memory.add(b["content"], b.get("kind", "fact"), b.get("tags", ""), int(b.get("importance", 1))))


@bp.put("/memory/<int:mid>")
@auth.login_required
def memory_update(mid):
    b = body()
    memory.update(mid, b.get("content"), b.get("kind"), b.get("tags"),
                  int(b["importance"]) if b.get("importance") else None)
    return ok()


@bp.delete("/memory/<int:mid>")
@auth.login_required
def memory_delete(mid):
    memory.delete(mid)
    return ok()


@bp.get("/memory/export")
@auth.login_required
def memory_export():
    return ok(file=f"/api/generated/{memory.export_json().name}")


@bp.get("/memory/search")
@auth.login_required
def memory_search():
    q = request.args.get("q", "")
    return ok(memories=memory.list_all(q=q), messages=memory.search_conversations(q))


# ============ Files ============
@bp.get("/files")
@auth.login_required
def files_list():
    return ok(**files.list_dir(request.args.get("path", ""), request.args.get("root", "storage")),
              usage=files.storage_usage())


@bp.get("/files/search")
@auth.login_required
def files_search():
    return ok(items=files.search(request.args.get("q", ""), request.args.get("root", "storage"),
                                 ext=request.args.get("ext")))


@bp.post("/files/op")
@auth.login_required
def files_op():
    b = body()
    op, root = b.get("op"), b.get("root", "storage")
    if op == "mkdir":
        return ok(item=files.make_dir(b["path"], root))
    if op == "write":
        return ok(item=files.write_file(b["path"], b.get("content", ""), root, bool(b.get("overwrite"))))
    if op == "rename":
        return ok(item=files.rename(b["path"], b["name"], root))
    if op in ("move", "copy"):
        return ok(item=files.move(b["path"], b["dest"], root, copy=op == "copy"))
    if op == "delete":
        return ok(**files.delete(b["path"], root))
    if op == "organize":
        return ok(**files.organize(b.get("path", ""), root, bool(b.get("dry_run"))))
    if op == "open":
        android_native.open_file(str(files.resolve(b["path"], root)))
        return ok()
    if op == "share":
        android_native.share_file(str(files.resolve(b["path"], root)))
        return ok()
    raise ValueError("অজানা অপারেশন")


@bp.get("/files/read")
@auth.login_required
def files_read():
    p = files.resolve(request.args.get("path", ""), request.args.get("root", "storage"))
    if p.is_dir():
        raise ValueError("এটি একটি ফোল্ডার — পড়ার জন্য একটি ফাইল বেছে নিন")
    if not p.exists():
        raise FileNotFoundError("ফাইল পাওয়া যায়নি")
    return ok(doc=documents.read_any(p))


@bp.get("/files/download")
@auth.login_required
def files_download():
    p = files.resolve(request.args.get("path", ""), request.args.get("root", "storage"))
    if not p.is_file():
        raise FileNotFoundError("ফাইল পাওয়া যায়নি")
    return send_from_directory(p.parent, p.name, as_attachment=request.args.get("dl") == "1")


@bp.post("/files/upload")
@auth.login_required
def files_upload():
    f = request.files.get("file")
    if not f:
        raise ValueError("ফাইল নেই")
    dest = request.form.get("path", "")
    item = files.save_bytes(f"{dest}/{secure_filename(f.filename) or 'upload'}".lstrip("/"), f.read(),
                            request.form.get("root", "storage"))
    return ok(item=item)


@bp.post("/documents/analyze")
@auth.login_required
def documents_analyze():
    """Upload PDF/DOCX/XLSX/CSV/PPTX/TXT -> text + AI summary / answer."""
    if "file" in request.files:
        p = save_upload()
    else:
        p = files.resolve(request.form.get("path") or body().get("path", ""), request.form.get("root", "storage"))
    doc = documents.read_any(p)
    q = request.form.get("question") or body().get("question")
    if q:
        doc["answer"] = llm.ask(f"ডকুমেন্ট '{doc['name']}':\n{doc['text'][:25000]}\n\nপ্রশ্ন: {q}")
    elif (request.form.get("summarize") or body().get("summarize")) not in (None, "0", "false", False):
        doc["summary"] = agent.summarize_text(doc["text"], request.form.get("style", "bullet"))
    return ok(doc=doc)


@bp.post("/documents/create")
@auth.login_required
def documents_create():
    b = body()
    if b.get("ai_prompt"):  # let AI write the content first
        b["content"] = llm.ask(f"{b['ai_prompt']}\n\nশুধু ডকুমেন্টের বিষয়বস্তু লিখুন"
                               + (" (CSV ফরম্যাটে, প্রথম লাইন হেডার)" if b.get("type") == "xlsx" else "")
                               + (" (প্রতিটি স্লাইড ফাঁকা লাইন দিয়ে আলাদা; প্রথম লাইন শিরোনাম, তারপর বুলেট)"
                                  if b.get("type") == "pptx" else ""))
        b["content"] = re.sub(r"^```\w*\n|```$", "", b["content"].strip(), flags=re.M)
    return ok(**tools.execute("create_document", {"type": b.get("type", "pdf"), "title": b.get("title", "Document"),
                                                  "content": b.get("content", "")}))


@bp.get("/generated")
@auth.login_required
def generated_list():
    items = sorted(config.GENERATED_DIR.iterdir(), key=lambda p: -p.stat().st_mtime)
    return ok(items=[{"name": p.name, "size": p.stat().st_size, "url": f"/api/generated/{p.name}",
                      "modified": p.stat().st_mtime} for p in items if p.is_file()][:200])


@bp.get("/generated/<path:name>")
@auth.login_required
def generated(name):
    return send_from_directory(config.GENERATED_DIR, name, as_attachment=request.args.get("dl") == "1")


@bp.get("/uploads/<path:name>")
@auth.login_required
def uploads(name):
    return send_from_directory(config.UPLOAD_DIR, name)


# ============ Vision / Camera / Video ============
@bp.post("/vision/analyze")
@auth.login_required
def vision_analyze():
    p = save_upload()
    mode = request.form.get("mode", "describe")
    q = request.form.get("question") or None
    if mode == "ocr":
        return ok(**media.ocr(p), image=f"/api/uploads/{p.name}")
    result = media.analyze_image(p, q, mode)
    objects = None
    if mode == "objects":
        m = re.search(r"\[.*\]", result, re.S)
        try:
            objects = json.loads(m.group(0)) if m else None
        except ValueError:
            objects = None
    return ok(result=result, objects=objects, image=f"/api/uploads/{p.name}")


@bp.post("/vision/compare")
@auth.login_required
def vision_compare():
    p1, p2 = save_upload("file1"), save_upload("file2")
    return ok(result=media.compare_images(p1, p2, request.form.get("question")))


@bp.post("/vision/enhance")
@auth.login_required
def vision_enhance():
    p = save_upload()
    ops = [o for o in (request.form.get("ops") or "autocontrast,sharpen").split(",") if o]
    out = media.enhance(p, ops)
    return ok(image=f"/api/generated/{out.name}")


@bp.post("/camera/capture")
@auth.login_required
def camera_capture():
    """Use the Android camera UI and optionally analyze the selected image."""
    cam = int(body().get("camera", 0))
    path = config.UPLOAD_DIR / f"camera_{int(time.time())}.jpg"
    raise android_native.AndroidBridgeError("Android standalone-এ camera permission-সহ Camera UI খুলে ছবি তুলুন, তারপর সেটি নির্বাচন করুন।")
    out = {"image": f"/api/uploads/{path.name}"}
    if body().get("analyze"):
        out["result"] = media.analyze_image(path, body().get("question"), body().get("mode", "describe"))
    return ok(**out)


@bp.post("/image/generate")
@auth.login_required
def image_generate():
    b = body()
    prompt = b.get("prompt", "")
    if b.get("enhance_prompt") and llm.configured_providers():
        prompt = llm.ask("Rewrite this as a detailed English image-generation prompt (one paragraph, no quotes): "
                         + prompt, temperature=0.7)
    out = media.generate_image(prompt, int(b.get("width", 768)), int(b.get("height", 768)),
                               int(b["seed"]) if b.get("seed") else None, b.get("model", "flux"))
    return ok(image=f"/api/generated/{out.name}", prompt=prompt)


@bp.post("/video/analyze")
@auth.login_required
def video_analyze():
    p = save_upload()
    action = request.form.get("action", "summary")
    if action == "transcribe":
        return ok(transcript=media.transcribe_media(p))
    if action == "scenes":
        return ok(scenes=media.detect_scenes(p), duration=media.video_duration(p))
    if action == "trim":
        out = media.trim_video(p, float(request.form.get("start", 0)), float(request.form.get("end", 10)))
        return ok(file=f"/api/generated/{out.name}")
    if action == "compress":
        out = media.compress_video(p)
        return ok(file=f"/api/generated/{out.name}")
    return ok(**media.analyze_video(p, request.form.get("question"), int(request.form.get("frames", 6))))


@bp.post("/video/script")
@auth.login_required
def video_script():
    b = body()
    return ok(script=llm.ask(f"বিষয়: {b.get('topic')}\nদৈর্ঘ্য: {b.get('length', '1 মিনিট')}\nপ্ল্যাটফর্ম: "
                             f"{b.get('platform', 'YouTube')}\n\nদৃশ্যভিত্তিক ভিডিও স্ক্রিপ্ট (সময়, দৃশ্য, ভয়েসওভার, "
                             "টেক্সট অন স্ক্রিন, B-roll) এবং এডিটিং পরামর্শ দিন।"))


# ============ Coding ============
@bp.post("/code/assist")
@auth.login_required
def code_assist():
    b = body()
    text = coding.assist(b.get("task", ""), b.get("code", ""), b.get("language", ""), b.get("action", "generate"))
    return ok(result=text, blocks=coding.extract_code_blocks(text))


@bp.post("/code/run")
@auth.login_required
def code_run():
    b = body()
    return ok(result=coding.run_code(b.get("code", ""), b.get("language", "python"), b.get("stdin", ""),
                                     min(int(b.get("timeout", 20)), 60)))


@bp.post("/code/fix")
@auth.login_required
def code_fix():
    """Run -> if error, AI fixes -> run again (up to 3 attempts). Real automated testing loop."""
    b = body()
    code, lang = b.get("code", ""), b.get("language", "python")
    attempts = []
    for i in range(3):
        r = coding.run_code(code, lang, b.get("stdin", ""))
        attempts.append({"attempt": i + 1, "result": r})
        if r["exit_code"] == 0 and not r["timed_out"]:
            return ok(code=code, attempts=attempts, success=True)
        fix = coding.assist(f"Error output:\n{r['compile_output']}\n{r['stderr']}\nFix the code. Return ONLY the "
                            "full corrected code in one code block.", code, lang, "debug")
        blocks = coding.extract_code_blocks(fix)
        if not blocks:
            break
        code = blocks[-1]["code"]
    return ok(code=code, attempts=attempts, success=False)


@bp.get("/code/runtimes")
@auth.login_required
def code_runtimes():
    return ok(runtimes=coding.available_runtimes())


@bp.post("/code/project")
@auth.login_required
def code_project():
    b = body()
    return ok(**coding.create_project(b.get("idea", ""), b.get("name", "")))


@bp.get("/code/projects")
@auth.login_required
def code_projects():
    return ok(items=coding.list_projects())


@bp.route("/code/projects/<project>/file", methods=["GET", "PUT"])
@auth.login_required
def code_project_file(project):
    if request.method == "GET":
        return ok(content=coding.project_file(project, request.args.get("path", "")))
    b = body()
    return ok(result=coding.project_file(project, b.get("path", ""), b.get("content", "")))


@bp.post("/code/projects/<project>/zip")
@auth.login_required
def code_project_zip(project):
    return ok(file=f"/api/generated/{coding.zip_project(project).name}")


@bp.post("/code/projects/<project>/test")
@auth.login_required
def code_project_test(project):
    return ok(**coding.run_project_tests(project))


# ============ Education ============
@bp.post("/edu/tutor")
@auth.login_required
def edu_tutor():
    b = body()
    return ok(result=education.tutor(b.get("mode", "explain"), b.get("text", "")))


@bp.post("/edu/quiz")
@auth.login_required
def edu_quiz():
    b = body()
    return ok(**education.make_quiz(b.get("subject", "General"), b.get("topic", ""), int(b.get("count", 5)),
                                    b.get("level", "medium")))


@bp.post("/edu/score")
@auth.login_required
def edu_score():
    b = body()
    education.record_score(b.get("subject"), b.get("topic"), b.get("score", 0), b.get("total", 0))
    return ok()


@bp.get("/edu/progress")
@auth.login_required
def edu_progress():
    return ok(**education.progress())


# ============ Smart home ============
@bp.get("/devices")
@auth.login_required
def devices():
    return ok(items=smarthome.list_devices())


@bp.post("/devices")
@auth.login_required
def device_add():
    b = body()
    cfg = b.get("config") or {}
    if isinstance(cfg, str):
        cfg = json.loads(cfg or "{}")
    return ok(id=smarthome.add(b["name"], b.get("kind", "light"), b.get("protocol", "http"), cfg, b.get("room", "")))


@bp.delete("/devices/<int:did>")
@auth.login_required
def device_delete(did):
    smarthome.delete(did)
    return ok()


@bp.post("/devices/<int:did>/control")
@auth.login_required
def device_control(did):
    b = body()
    return ok(**smarthome.control(did, b.get("action", "toggle"), b.get("value")))


@bp.get("/devices/check")
@auth.login_required
def devices_check():
    return ok(items=smarthome.check_all())


@bp.get("/devices/homeassistant")
@auth.login_required
def devices_ha():
    return ok(items=smarthome.ha_entities())


# ============ Automation ============
@bp.get("/automations")
@auth.login_required
def automations():
    items = db.query("SELECT * FROM automations ORDER BY id DESC")
    logs = db.query("SELECT l.*, a.name FROM automation_logs l LEFT JOIN automations a ON a.id=l.automation_id "
                    "ORDER BY l.id DESC LIMIT 40")
    return ok(items=items, logs=logs)


@bp.post("/automations")
@auth.login_required
def automation_add():
    b = body()
    if b.get("trigger_type") not in ("daily", "interval", "battery_below"):
        raise ValueError("trigger_type হবে daily / interval / battery_below")
    return ok(id=db.execute(
        "INSERT INTO automations(name,trigger_type,trigger_value,action_type,action_value,enabled,created_at) "
        "VALUES(?,?,?,?,?,1,?)", (b["name"], b["trigger_type"], str(b["trigger_value"]), b["action_type"],
                                  b.get("action_value", ""), time.time())))


@bp.patch("/automations/<int:aid>")
@auth.login_required
def automation_toggle(aid):
    db.execute("UPDATE automations SET enabled=? WHERE id=?", (1 if body().get("enabled") else 0, aid))
    return ok()


@bp.post("/automations/<int:aid>/run")
@auth.login_required
def automation_run(aid):
    a = db.query_one("SELECT * FROM automations WHERE id=?", (aid,))
    if not a:
        raise ValueError("পাওয়া যায়নি")
    success, result = scheduler.run_automation(a)
    return ok(success=bool(success), result=result)


@bp.delete("/automations/<int:aid>")
@auth.login_required
def automation_delete(aid):
    db.execute("DELETE FROM automations WHERE id=?", (aid,))
    return ok()


# ============ Data / Finance / Calculator ============
@bp.post("/calc")
@auth.login_required
def calc_eval():
    expr = body().get("expression", "")
    r = calc.calculate(expr)
    db.execute("INSERT INTO calc_history(expression,result,created_at) VALUES(?,?,?)", (expr, str(r), time.time()))
    return ok(result=r)


@bp.get("/calc/history")
@auth.login_required
def calc_history():
    return ok(items=db.query("SELECT * FROM calc_history ORDER BY id DESC LIMIT 50"))


@bp.delete("/calc/history")
@auth.login_required
def calc_history_clear():
    db.execute("DELETE FROM calc_history")
    return ok()


@bp.post("/calc/convert")
@auth.login_required
def calc_convert():
    b = body()
    if b.get("currency"):
        return ok(result=web.currency(float(b["value"]), b["from"], b["to"]))
    return ok(result=calc.convert_unit(float(b["value"]), b["from"], b["to"]))


@bp.post("/calc/finance")
@auth.login_required
def calc_finance():
    b = body()
    kind = b.get("kind")
    if kind == "emi":
        return ok(result=calc.emi(float(b["principal"]), float(b["rate"]), int(b["months"])))
    if kind == "compound":
        return ok(result=calc.compound_interest(float(b["principal"]), float(b["rate"]), float(b["years"])))
    if kind == "percent":
        return ok(result=calc.percentage(float(b["part"]), float(b["whole"])))
    if kind == "change":
        return ok(result=calc.percent_change(float(b["old"]), float(b["new"])))
    raise ValueError("অজানা হিসাব")


@bp.get("/expenses")
@auth.login_required
def expenses():
    m = request.args.get("month")
    return ok(items=finance.list_month(m), summary=finance.summary(m))


@bp.post("/expenses")
@auth.login_required
def expense_add():
    b = body()
    eid = finance.add(float(b["amount"]), b.get("kind", "expense"), b.get("category", "other"), b.get("note", ""))
    s = finance.summary()
    if s["alert"]:
        scheduler.alert("বাজেট সতর্কতা", s["alert"], level="warning")
    return ok(id=eid, summary=s)


@bp.delete("/expenses/<int:eid>")
@auth.login_required
def expense_delete(eid):
    finance.delete(eid)
    return ok()


@bp.post("/budget")
@auth.login_required
def budget():
    b = body()
    finance.set_budget(b.get("month") or time.strftime("%Y-%m"), float(b["amount"]))
    return ok()


@bp.get("/expenses/export")
@auth.login_required
def expenses_export():
    rows = [["date", "kind", "category", "amount", "note"]]
    for e in finance.list_month(request.args.get("month")):
        rows.append([time.strftime("%Y-%m-%d", time.localtime(e["spent_at"])), e["kind"], e["category"],
                     e["amount"], e["note"]])
    p = documents.create_xlsx(f"expenses_{request.args.get('month') or time.strftime('%Y-%m')}", rows)
    return ok(file=f"/api/generated/{p.name}")


@bp.post("/data/analyze")
@auth.login_required
def data_analyze():
    p = save_upload()
    a = documents.analyze_spreadsheet(p)
    q = request.form.get("question")
    if q or request.form.get("insights"):
        stats = json.dumps(a["columns"], ensure_ascii=False, default=str)[:6000]
        a["ai"] = llm.ask(f"Spreadsheet '{p.name}' ({a['rows']} rows). Column stats: {stats}\nPreview:\n"
                          f"{a['preview_text'][:5000]}\n\n" + (f"প্রশ্ন: {q}" if q else
                                                               "মূল অন্তর্দৃষ্টি, প্রবণতা ও অস্বাভাবিকতা বাংলায় দিন।"))
    return ok(analysis=a)


# ============ Communication ============
@bp.get("/sms")
@auth.login_required
def sms():
    return ok(items=comms.sms_list(int(request.args.get("limit", 30))))


@bp.post("/sms/send")
@auth.login_required
def sms_send():
    b = body()
    return ok(result=tools.execute("send_sms", {"number": b["number"], "text": b["text"]}))


@bp.get("/contacts")
@auth.login_required
def contacts():
    return ok(items=comms.contact_search(request.args.get("q", "")))


@bp.get("/email")
@auth.login_required
def email_list():
    return ok(items=comms.list_emails(request.args.get("q"), int(request.args.get("limit", 15))))


@bp.post("/email/send")
@auth.login_required
def email_send():
    b = body()
    return ok(result=tools.execute("send_email", {"to": b["to"], "subject": b["subject"], "body": b["body"]}))


@bp.post("/write")
@auth.login_required
def write_assist():
    """Drafts: email/SMS/reply/caption/story/poem/translation/meeting summary..."""
    b = body()
    kinds = {
        "email": "একটি পেশাদার ইমেইল লিখুন", "reply": "এই বার্তার একটি ভদ্র উত্তর লিখুন",
        "sms": "একটি সংক্ষিপ্ত SMS লিখুন", "summary": "সারসংক্ষেপ করুন এবং গুরুত্বপূর্ণ বিষয়/করণীয় বের করুন",
        "meeting": "এই মিটিং নোট/ট্রান্সক্রিপ্ট থেকে মিটিং সারাংশ, সিদ্ধান্ত ও action items তৈরি করুন",
        "translate": f"{b.get('target', 'English')} ভাষায় অনুবাদ করুন",
        "story": "একটি সৃজনশীল গল্প লিখুন", "poem": "একটি সুন্দর কবিতা লিখুন",
        "caption": "সোশ্যাল মিডিয়ার জন্য ৫টি আকর্ষণীয় ক্যাপশন ও হ্যাশট্যাগ দিন",
        "music": "একটি মৌলিক গানের কথা, সুরের ধারণা (স্কেল, তাল, কর্ড প্রগ্রেশন) দিন",
        "youtube": "YouTube কনটেন্ট প্ল্যান দিন: ভিডিও আইডিয়া, টাইটেল, থাম্বনেইল আইডিয়া, SEO ট্যাগ, পোস্টিং সময়সূচি",
        "ideas": "১০টি সৃজনশীল ও বাস্তবসম্মত আইডিয়া দিন", "game": "গেম ডিজাইন ডকুমেন্ট ও মেকানিক্স তৈরি করুন",
        "presentation": "প্রেজেন্টেশনের স্লাইড-বাই-স্লাইড কাঠামো ও ডিজাইন পরামর্শ দিন",
        "animation": "অ্যানিমেশনের স্টোরিবোর্ড ও দৃশ্য পরিকল্পনা দিন",
        "decision": "বিভিন্ন বিকল্প বিশ্লেষণ করুন (সুবিধা/অসুবিধা/ঝুঁকি টেবিল), তারপর যুক্তিসহ সুপারিশ দিন",
        "scenario": "সম্ভাব্য পরিস্থিতি (best/likely/worst case) বিশ্লেষণ করুন",
        "science": "বৈজ্ঞানিক/প্রযুক্তিগত বিশ্লেষণ করুন: মডেল, সমীকরণ, অনুমান, সীমাবদ্ধতা ও যাচাই পদ্ধতি সহ",
        "compare": "প্রযুক্তি/পণ্যগুলোর বিস্তারিত তুলনা টেবিল ও সুপারিশ দিন",
    }
    instr = kinds.get(b.get("kind", "ideas"), "লিখুন")
    return ok(result=llm.ask(f"{instr}।\nটোন: {b.get('tone', 'স্বাভাবিক')}\n\n{b.get('text', '')}", temperature=0.8))


# ============ Security ============
@bp.post("/security/password")
@auth.login_required
def sec_password():
    b = body()
    if b.get("check"):
        return ok(result=security.password_strength(b["check"]))
    return ok(password=security.generate_password(int(b.get("length", 16)), b.get("symbols", True) is not False))


@bp.post("/security/link")
@auth.login_required
def sec_link():
    return ok(result=security.check_link(body().get("url", "")))


@bp.post("/security/file")
@auth.login_required
def sec_file():
    p = save_upload()
    try:
        return ok(result=security.analyze_file(p))
    finally:
        try:
            p.unlink()
        except OSError:
            pass


@bp.get("/security/logins")
@auth.login_required
def sec_logins():
    return ok(items=security.login_history())


@bp.post("/security/backup")
@auth.login_required
def sec_backup():
    return ok(file=f"/api/generated/{security.export_backup().name}")


@bp.post("/security/wipe")
@auth.login_required
def sec_wipe():
    b = body()
    if b.get("confirm") != "DELETE":
        raise ValueError("নিশ্চিত করতে confirm='DELETE' লিখুন")
    security.wipe_table(b.get("table", ""))
    return ok()


# ============ Settings ============
ENV_KEYS = ["AI_PROVIDER", "GEMINI_API_KEY", "GEMINI_MODEL", "GROQ_API_KEY", "GROQ_MODEL", "OPENROUTER_API_KEY",
            "OPENROUTER_MODEL", "OPENAI_API_KEY", "OPENAI_BASE_URL", "OPENAI_MODEL", "OLLAMA_ENABLED", "OLLAMA_URL",
            "OLLAMA_MODEL", "EMAIL_ADDRESS", "EMAIL_APP_PASSWORD", "EMAIL_SMTP_HOST", "EMAIL_IMAP_HOST",
            "HOME_ASSISTANT_URL", "HOME_ASSISTANT_TOKEN", "VIRUSTOTAL_API_KEY", "DEFAULT_CITY"]
SECRET_KEYS = {k for k in ENV_KEYS if "KEY" in k or "PASSWORD" in k or "TOKEN" in k}


def _mask(v):
    return (v[:4] + "•" * 6 + v[-3:]) if v and len(v) > 8 else ("•" * len(v) if v else "")


@bp.get("/settings")
@auth.login_required
def settings_get():
    envs = {k: (_mask(os.environ.get(k, "")) if k in SECRET_KEYS else os.environ.get(k, "")) for k in ENV_KEYS}
    return ok(env=envs, profile=db.get_setting("profile", {}), ui=db.get_setting("ui", {}),
              memory_enabled=db.get_setting("memory_enabled", True),
              assistant_style=db.get_setting("assistant_style", ""), ai=llm.status(), keys=_key_info(),
              android_native=android_native.available(), native_android=True, files_root=str(config.FILES_ROOT), version=config.APP_VERSION)


@bp.post("/settings")
@auth.login_required
def settings_save():
    b = body()
    if "profile" in b:
        db.set_setting("profile", b["profile"])
    if "ui" in b:
        db.set_setting("ui", b["ui"])
    if "memory_enabled" in b:
        db.set_setting("memory_enabled", bool(b["memory_enabled"]))
    if "assistant_style" in b:
        db.set_setting("assistant_style", b["assistant_style"])
    if "env" in b:
        _write_env({k: v for k, v in b["env"].items() if k in ENV_KEYS and "•" not in str(v)})
    return ok(ai=llm.status())


def _write_env(updates: dict):
    """Persist ordinary settings in .env; use Android Keystore for secrets on-device."""
    path = getattr(config, "ENV_FILE", config.BASE_DIR / ".env")
    secure_names = {k for k in updates if secret_store.is_sensitive_name(k) and secret_store.available()}
    for key in secure_names:
        # A secret is written to the Keystore first; only then is its plaintext env line removed.
        secret_store.set(key, str(updates[key]))
        if secret_store.get(key, "") != str(updates[key] or ""):
            raise RuntimeError(f"Encrypted secret verification failed for {key}")

    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    done = set()
    kept = []
    for line in lines:
        key = line.split("=", 1)[0].strip()
        if key in secure_names:
            continue
        if key in updates:
            kept.append(f"{key}={updates[key]}")
            done.add(key)
        else:
            kept.append(line)
    for key, value in updates.items():
        if key in secure_names:
            continue
        if key not in done:
            kept.append(f"{key}={value}")
        os.environ[key] = str(value)
    path.write_text("\n".join(kept) + "\n", encoding="utf-8")
    try:
        path.chmod(0o600)
    except OSError:
        pass


def _persist_model(var, model):
    """Called by llm.py when a retired model was replaced: Settings then shows the model that works."""
    if os.environ.get(var, "").strip() != model:
        _write_env({var: model})


llm.HEAL_HOOK = _persist_model


def _mask_key(k):
    return k[:4] + "••••••" + k[-4:] if len(k) > 12 else "••••"


def _key_info():
    """Per-provider list of (masked) API keys + their last known state. Never returns a full key."""
    out = {}
    for pid, (var, name) in llm.KEY_PROVIDERS.items():
        ks = llm.split_keys(os.environ.get(var, ""))
        out[pid] = {"name": name, "count": len(ks),
                    "keys": [{"mask": _mask_key(k), "state": llm.key_state(k)} for k in ks]}
    return out


def _verify_many(items):
    from concurrent.futures import ThreadPoolExecutor
    if not items:
        return []
    with ThreadPoolExecutor(max_workers=min(6, len(items))) as ex:
        return list(ex.map(lambda it: llm.verify_key(it[1], it[0]), items))


@bp.get("/settings/keys")
@auth.login_required
def settings_keys_get():
    return ok(keys=_key_info(), ai=llm.status(), preferred=os.environ.get("AI_PROVIDER", "auto"))


@bp.post("/settings/keys")
@auth.login_required
def settings_keys_change():
    """Add / delete / clear API keys of one provider (several keys per provider are supported)."""
    b = body()
    action, target = b.get("action", "add"), b.get("provider", "")
    if target not in llm.KEY_PROVIDERS:
        raise ValueError("অজানা provider")
    var = llm.KEY_PROVIDERS[target][0]
    cur = llm.split_keys(os.environ.get(var, ""))
    msgs, added = [], 0
    if action == "delete":
        i = int(b.get("index", -1))
        if not 0 <= i < len(cur):
            raise ValueError("কী পাওয়া যায়নি")
        llm.forget_key_state(cur.pop(i))
        _write_env({var: ",".join(cur)})
    elif action == "clear":
        for k in cur:
            llm.forget_key_state(k)
        _write_env({var: ""})
    elif action == "add":
        parts = llm.split_keys(b.get("keys", ""))
        if not parts:
            raise ValueError("আগে কী পেস্ট করুন")
        custom_openai = target == "openai" and env_openai_custom()
        items = []
        for k in parts:
            d = llm.detect_provider(k)
            if d == "anthropic":
                msgs.append(f"✕ {_mask_key(k)} — Anthropic কী OpenAI-compatible নয়, এখানে চলবে না")
                continue
            if d is None and custom_openai:
                d = "openai"
            if d is None:
                msgs.append(f"✕ {_mask_key(k)} — কী-র ফরম্যাট চেনা যায়নি")
                continue
            if k in llm.split_keys(os.environ.get(llm.KEY_PROVIDERS[d][0], "")):
                msgs.append(f"• {_mask_key(k)} — আগেই যোগ করা আছে")
                continue
            if d != target:
                msgs.append(f"ℹ️ {_mask_key(k)} → {llm.KEY_PROVIDERS[d][1]}-এ রাখা হলো")
            items.append((k, d))
        results = _verify_many(items)
        add, unchecked = {}, ""
        for (k, d), (state, msg) in zip(items, results):
            if state == "bad":
                msgs.append(f"✕ {_mask_key(k)} — {msg}")
                continue
            if state in ("net", "unk"):
                unchecked = msg
            llm.mark_key(k, state)
            add.setdefault(d, []).append(k)
        if unchecked:
            msgs.append(f"ℹ️ কিছু কী যাচাই করা যায়নি ({unchecked}) — তবুও সেভ হয়েছে")
        for d, ks in add.items():
            dvar = llm.KEY_PROVIDERS[d][0]
            _write_env({dvar: ",".join(llm.split_keys(os.environ.get(dvar, "")) + ks)})
            added += len(ks)
    else:
        raise ValueError("অজানা action")
    return ok(added=added, messages=msgs, keys=_key_info(), ai=llm.status())


def env_openai_custom():
    return os.environ.get("OPENAI_BASE_URL", "").strip().rstrip("/") not in ("", "https://api.openai.com/v1")


@bp.post("/settings/keys/test")
@auth.login_required
def settings_keys_test():
    """Real check of every key of one provider (calls the provider's /models endpoint)."""
    target = body().get("provider", "")
    if target not in llm.KEY_PROVIDERS:
        raise ValueError("অজানা provider")
    ks = llm.split_keys(os.environ.get(llm.KEY_PROVIDERS[target][0], ""))
    if not ks:
        raise ValueError("এই provider-এ কোনো কী নেই")
    results = _verify_many([(k, target) for k in ks])
    for k, (state, _m) in zip(ks, results):
        if state in ("ok", "limit", "bad"):
            llm.mark_key(k, state)
    working = sum(1 for st, _ in results if st in ("ok", "limit"))
    return ok(working=working, total=len(ks), results=[{"state": st, "msg": m} for st, m in results],
              keys=_key_info(), ai=llm.status())


@bp.post("/settings/test-ai")
@auth.login_required
def settings_test_ai():
    """Tests every configured provider on its own and reports which model really answered."""
    t0 = time.time()
    if not llm.configured_providers():
        raise llm.LLMError("কোনো AI API Key সেট করা নেই। আগে Groq বা Gemini key যোগ করুন।")
    results = llm.diagnose()
    good = next((r for r in results if r["ok"]), None)
    return ok(reply=good["reply"] if good else "", provider=good["provider"] if good else None,
              model=good.get("model") if good else None, ms=int((time.time() - t0) * 1000),
              results=results, working=sum(1 for r in results if r["ok"]), total=len(results), ai=llm.status())


@bp.post("/settings/models")
@auth.login_required
def settings_models():
    """Live list of models a provider's key can use (fills the model pickers in Settings)."""
    return ok(**llm.models_for(body().get("provider", "")))
