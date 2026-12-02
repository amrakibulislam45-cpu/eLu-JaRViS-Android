"""
JARVIS Brain - multi-step AI agent.

Flow for every message (text or voice):
 1. Quick offline intents (time, date, battery, calculator, "remember ...", open app, torch ...)
    -> instant answers, also work with NO internet / NO API key.
 2. Otherwise the AI model is called with: persona + user profile + relevant memories +
    recent conversation + the tool catalog.
 3. If the model asks for a tool, the tool really runs, the result is fed back, and the
    loop continues (max 6 steps) until a final answer. Sensitive tools only create a
    pending action that the user must approve.
"""
import json
import re
import time
from datetime import datetime

from .. import database as db
from . import assistant, calc, device, llm, memory, android_native, tools, web

MAX_STEPS = 6

PERSONA = """You are J.A.R.V.I.S. of the app "eLu JaRViS" - a highly intelligent, loyal, witty and polite personal AI
assistant inspired by Tony Stark's JARVIS. Address the user as "{title}". Be concise, warm and precise.
- Reply in the same language the user used (Bangla -> natural Bangla, English -> English).
- Never invent facts. For current events, prices, weather, news, or anything time-sensitive, use tools.
- When you used web results, cite sources as markdown links [site](url).
- Never claim an action happened unless a tool result confirms it.
- Use tools whenever they help. You may call several tools one after another.
- Break complex tasks into steps; verify results before answering.
Current date/time: {now} (timezone of the phone).
"""

TOOL_PROTOCOL = """
TOOLS YOU CAN USE:
{catalog}

To call a tool, reply with ONLY this block and nothing else:
```tool
{{"tool": "tool_name", "args": {{"arg": "value"}}}}
```
You will then receive TOOL_RESULT. When you have enough information, reply normally to the user (no tool block).
"""


def _profile_text():
    p = db.get_setting("profile", {}) or {}
    parts = [f"{k}: {v}" for k, v in p.items() if v]
    return "; ".join(parts)


def build_system(user_text: str):
    prof = db.get_setting("profile", {}) or {}
    title = prof.get("call_me") or prof.get("name") or "Sir"
    sys = PERSONA.format(title=title, now=datetime.now().strftime("%A, %d %B %Y %I:%M %p"))
    pt = _profile_text()
    if pt:
        sys += f"\nUSER PROFILE: {pt}\n"
    mems = memory.relevant(user_text)
    if mems:
        sys += "\nTHINGS YOU REMEMBER ABOUT THE USER:\n" + "\n".join(f"- {m['content']}" for m in mems) + "\n"
    style = db.get_setting("assistant_style", "")
    if style:
        sys += f"\nSTYLE PREFERENCE: {style}\n"
    sys += TOOL_PROTOCOL.format(catalog=tools.catalog_text())
    return sys


def parse_tool_call(text: str):
    m = re.search(r"```tool\s*(\{.*?\})\s*```", text, re.S)
    raw = m.group(1) if m else None
    if not raw:
        s = text.strip()
        if s.startswith("{") and '"tool"' in s:
            raw = s
        else:
            m2 = re.search(r"```(?:json)?\s*(\{\s*\"tool\".*?\})\s*```", text, re.S)
            raw = m2.group(1) if m2 else None
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except ValueError:
        try:
            data = json.loads(raw[: raw.rfind("}") + 1])
        except ValueError:
            return None
    if isinstance(data, dict) and data.get("tool"):
        return {"tool": data["tool"], "args": data.get("args") or {}}
    return None


def _short(obj, limit=3500):
    s = json.dumps(obj, ensure_ascii=False, default=str) if not isinstance(obj, str) else obj
    return s if len(s) <= limit else s[:limit] + "...(truncated)"


# ---------------- Offline quick intents ----------------
BN_NUM = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")


def quick_intent(text: str):
    t = text.strip()
    low = t.lower()
    # Remember
    rem = memory.extract_remember(t)
    if rem:
        memory.add(rem, "fact")
        return f"ঠিক আছে, মনে রাখলাম: \"{rem}\"", [{"tool": "save_memory", "ok": True}]
    # Calculator
    expr = re.sub(r"^(calculate|calc|হিসাব করো|হিসাব কর|কত হয়|কত)\s*", "", low).strip(" ?=")
    if calc.looks_like_math(expr):
        try:
            r = calc.calculate(expr)
            db.execute("INSERT INTO calc_history(expression,result,created_at) VALUES(?,?,?)",
                       (expr, str(r), time.time()))
            return f"{expr} = {r}", [{"tool": "calculate", "ok": True}]
        except calc.CalcError:
            pass
    # Time / date
    if re.fullmatch(r"(what('?s| is) the )?time( now)?\??|সময় কত\??|এখন কয়টা বাজে\??|কয়টা বাজে\??|এখন কটা বাজে\??", low):
        return f"এখন সময় {datetime.now().strftime('%I:%M %p')}", []
    if re.fullmatch(r"(what('?s| is) )?(the |today'?s )?date( today)?\??|আজ কত তারিখ\??|আজকের তারিখ( কত)?\??", low):
        return f"আজ {datetime.now().strftime('%A, %d %B %Y')}", []
    # Battery
    if re.search(r"\bbattery\b|ব্যাটারি|চার্জ কত", low) and len(low) < 40:
        try:
            b = android_native.battery()
            return (f"ব্যাটারি {b.get('percentage')}% ({b.get('status')}), তাপমাত্রা "
                    f"{b.get('temperature', 0):.1f}°C"), [{"tool": "device_status", "ok": True}]
        except android_native.AndroidBridgeError as e:
            return str(e), []
    # Flashlight
    if re.search(r"(torch|flash ?light|টর্চ|ফ্ল্যাশ)", low) and len(low) < 40:
        on = not re.search(r"\boff\b|বন্ধ|নিভাও", low)
        try:
            android_native.torch(on)
            return ("টর্চ জ্বালানো হয়েছে" if on else "টর্চ বন্ধ করা হয়েছে"), [{"tool": "flashlight", "ok": True}]
        except android_native.AndroidBridgeError as e:
            return str(e), []
    # Open app
    m = re.match(r"^(?:open|launch|start)\s+(.+?)(?:\s+app)?$", low) or \
        re.match(r"^(.+?)\s+(?:অ্যাপ\s*)?(?:খোলো|খুলো|চালু করো|ওপেন করো|ওপেন কর|খোল)$", low)
    if m and len(m.group(1)) < 30:
        name = m.group(1).strip()
        try:
            return device.open_app(name), [{"tool": "open_app", "ok": True}]
        except android_native.AndroidBridgeError as e:
            if "খুঁজে পাওয়া যায়নি" not in str(e):
                return str(e), [{"tool": "open_app", "ok": False}]
    return None


def offline_fallback(text: str):
    """When no AI provider is configured or the internet is down: keyword-based help."""
    low = text.lower()
    m = re.search(r"(?:remind me|রিমাইন্ড|মনে করিয়ে দিও|মনে করিয়ে দিবে|মনে করিয়ে দাও)(.*)", low)
    if m:
        dt = assistant.parse_when(text)
        if dt:
            title = re.sub(r"(remind me( to)?|রিমাইন্ড( করো)?|মনে করিয়ে (দিও|দিবে|দাও))", "", text, flags=re.I).strip()
            assistant.add_reminder(title or "Reminder", dt.timestamp())
            return f"রিমাইন্ডার সেট হয়েছে: {dt.strftime('%d %b %I:%M %p')}"
    if re.search(r"weather|আবহাওয়া", low):
        try:
            w = web.weather(db.get_setting("profile", {}).get("city") or "Dhaka")
            return f"{w['place']}: {w['temp']}°C, {w['desc']}, আর্দ্রতা {w['humidity']}%"
        except web.WebError as e:
            return str(e)
    if re.search(r"report|রিপোর্ট", low):
        return assistant.report(7 if re.search(r"week|সাপ্তাহিক", low) else 1)["text"]
    return ("AI মডেল এখন সংযুক্ত নেই। Settings > AI Provider-এ একটি FREE Gemini/Groq API key দিন। "
            "অফলাইনে আমি সময়, তারিখ, ক্যালকুলেটর, ব্যাটারি, টর্চ, অ্যাপ খোলা, রিমাইন্ডার, "
            "নোট ও মেমোরি সংরক্ষণ করতে পারি।")


# ---------------- Main agent ----------------
def run(user_text: str, conversation_id: int = None, images=None, use_tools: bool = True, mode: str = "chat"):
    started = time.time()
    if not conversation_id:
        conversation_id = memory.new_conversation(user_text[:60] or "নতুন কথোপকথন", mode)
    memory.add_message(conversation_id, "user", user_text, {"images": len(images or [])})

    trace, sources, media_out, pending = [], [], [], []
    reply, provider = None, None

    if not images:
        q = quick_intent(user_text)
        if q:
            reply, trace = q
            provider = "local"

    if reply is None:
        if not llm.configured_providers():
            reply, provider = offline_fallback(user_text), "offline"
        else:
            messages = [{"role": "system", "content": build_system(user_text)}]
            for h in memory.history(conversation_id, 16)[:-1]:
                messages.append({"role": h["role"] if h["role"] in ("user", "assistant") else "user",
                                 "content": h["content"]})
            messages.append({"role": "user", "content": user_text})
            try:
                for step in range(MAX_STEPS):
                    out, provider = llm.chat(messages, images=images if step == 0 else None)
                    call = parse_tool_call(out) if use_tools else None
                    if not call:
                        reply = out
                        break
                    name, args = call["tool"], call["args"]
                    entry = {"tool": name, "args": args}
                    try:
                        result = tools.execute(name, args)
                        entry["ok"] = True
                        if isinstance(result, dict) and result.get("pending_confirmation"):
                            pending.append({"id": result["pending_confirmation"],
                                            "summary": tools.describe(name, args)})
                        if name in ("web_search", "news") and isinstance(result, list):
                            sources += [{"title": r.get("title"), "url": r.get("url")} for r in result[:6]]
                        if name == "read_url" and isinstance(result, dict):
                            sources.append({"title": result.get("title"), "url": result.get("url")})
                        if name == "generate_image" and isinstance(result, dict):
                            media_out.append({"type": "image", "url": result["image"]})
                        if name == "create_document" and isinstance(result, dict):
                            media_out.append({"type": "file", "url": result["download"], "name": result["file"]})
                        if name in ("image_search", "video_search") and isinstance(result, list):
                            media_out.append({"type": name, "items": result})
                    except Exception as e:  # tool failed -> tell the model, it can explain / retry
                        result = {"error": str(e)}
                        entry["ok"] = False
                    entry["result"] = _short(result, 600)
                    trace.append(entry)
                    messages.append({"role": "assistant", "content": out})
                    messages.append({"role": "user", "content": f"TOOL_RESULT {name}: {_short(result)}"})
                else:
                    messages.append({"role": "user", "content": "Now give the final answer to the user without tools."})
                    reply, provider = llm.chat(messages)
            except llm.LLMError as e:
                reply = offline_fallback(user_text) + f"\n\n(AI error: {e})"
                provider = "offline"

    reply = (reply or "").strip() or "দুঃখিত, আমি উত্তর তৈরি করতে পারিনি।"
    meta = {"provider": provider, "tools": trace, "sources": sources, "media": media_out, "pending": pending,
            "ms": int((time.time() - started) * 1000)}
    memory.add_message(conversation_id, "assistant", reply, meta)
    return {"conversation_id": conversation_id, "reply": reply, **meta}


# ---------------- Research ----------------
def research(topic: str, depth: int = 4, save_as: str = "md"):
    """Multi-source research report with citations."""
    results = web.search(topic, 10)
    if not results:
        raise web.WebError("কোনো উৎস পাওয়া যায়নি")
    pages = []
    for r in results:
        if len(pages) >= depth:
            break
        try:
            p = web.fetch_page(r["url"], 6000)
            if len(p["text"]) > 300:
                pages.append({"title": p["title"] or r["title"], "url": r["url"], "text": p["text"]})
        except web.WebError:
            continue
    if not pages:
        pages = [{"title": r["title"], "url": r["url"], "text": r["snippet"]} for r in results[:depth]]
    corpus = "\n\n".join(f"[{i + 1}] {p['title']} ({p['url']})\n{p['text'][:5000]}" for i, p in enumerate(pages))
    prompt = (f"বিষয়: {topic}\n\nনিচের উৎসগুলো পড়ে একটি গবেষণা রিপোর্ট বাংলায় markdown-এ লিখুন:\n"
              "# শিরোনাম\n## সারসংক্ষেপ\n## মূল তথ্য (প্রতিটি তথ্যের পরে [n] উৎস নম্বর)\n"
              "## বিভিন্ন উৎসের তুলনা (মিল/অমিল)\n## তথ্য যাচাই ও সতর্কতা\n## উপসংহার\n"
              "উৎসে নেই এমন তথ্য বানাবেন না।\n\nউৎস:\n" + corpus)
    report = llm.ask(prompt, temperature=0.3)
    report += "\n\n## উৎস তালিকা\n" + "\n".join(f"{i + 1}. [{p['title']}]({p['url']})" for i, p in enumerate(pages))
    from . import documents
    path = documents.create_pdf(f"Research {topic}", report) if save_as == "pdf" else \
        documents.create_text(f"research_{topic}", report, "md")
    return {"topic": topic, "report": report, "sources": [{"title": p["title"], "url": p["url"]} for p in pages],
            "file": f"/api/generated/{path.name}"}


def summarize_text(text: str, style: str = "bullet") -> str:
    styles = {"bullet": "মূল পয়েন্টগুলো বুলেট আকারে", "short": "৩-৪ বাক্যে", "detailed": "বিস্তারিতভাবে অনুচ্ছেদে",
              "extract": "গুরুত্বপূর্ণ তথ্য (নাম, তারিখ, সংখ্যা, সিদ্ধান্ত) টেবিল আকারে"}
    return llm.ask(f"নিচের লেখাটির {styles.get(style, styles['bullet'])} সারসংক্ষেপ বাংলায় দিন:\n\n{text[:30000]}",
                   temperature=0.3)
