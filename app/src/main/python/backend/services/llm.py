"""
AI model connection layer.

Supported providers (choose any; free options marked):
  - Google Gemini  (FREE tier available, supports images/audio)  -> GEMINI_API_KEY
  - Groq           (FREE tier, very fast, Whisper speech-to-text) -> GROQ_API_KEY
  - OpenRouter     (has FREE models)                              -> OPENROUTER_API_KEY
  - OpenAI or any OpenAI-compatible server (paid)                 -> OPENAI_API_KEY
  - Ollama         (FREE, fully offline, runs on the phone/PC)    -> OLLAMA_URL

With AI_PROVIDER=auto the first configured provider is used and the next one
is tried automatically if a request fails (multi-model fallback).

Model names are never a single point of failure: when a provider reports that the saved
model is retired / not free / not accessible, a working model is chosen from the provider's
live model list (see _with_model). Leave a model field empty or write "auto" to always
use the best available model.
"""
import base64
import logging
import re
import time

import requests
from urllib.parse import quote

from ..config import env

log = logging.getLogger("jarvis.llm")
TIMEOUT = 90


class LLMError(Exception):
    def __init__(self, msg="", status=None, code="", raw=""):
        super().__init__(msg)
        self.status = status  # HTTP status when the failure came from a provider
        self.code = code      # provider error code, e.g. "model_not_found"
        self.raw = raw        # lower-cased provider message (used to classify the error)


def _http_error(label, r):
    """Short, readable LLMError built from a failed provider response."""
    msg, code = "", ""
    try:
        data = r.json()
        err = data.get("error", data) if isinstance(data, dict) else data
        if isinstance(err, dict):
            msg = str(err.get("message") or "")
            code = str(err.get("code") or err.get("type") or err.get("status") or "")
        elif isinstance(err, str):
            msg = err
    except ValueError:
        pass
    if not msg:
        msg = (r.text or "").strip()
    raw = f"{code} {msg} {(r.text or '')[:600]}".lower()
    short = re.sub(r"\s+", " ", msg).strip()[:220]
    return LLMError(f"{label} {r.status_code}: {short}", status=r.status_code, code=code, raw=raw)


# ---------------- Multi-key support (one provider, many keys) ----------------
# Keys of one provider are stored comma-separated in the same .env variable
# (GROQ_API_KEY=key1,key2). A single key behaves exactly like before. When a
# key hits its free limit (429) or is rejected (401/403) the next key is used.
_cool = {}  # key -> epoch seconds until which it should be skipped
_verified = set()  # keys that passed a real check
LIMIT_COOLDOWN = 60
BAD_COOLDOWN = 3600


def split_keys(raw):
    out = []
    for k in re.split(r"[\s,;]+", raw or ""):
        k = k.strip().strip("\"'`")
        if k and k not in out:
            out.append(k)
    return out


def key_state(key):
    """'bad' | 'limit' | 'ok' (verified) | None (not checked yet)"""
    until = _cool.get(key)
    if not until or until <= time.time():
        return "ok" if key in _verified else None
    return "bad" if until - time.time() > LIMIT_COOLDOWN + 5 else "limit"


def forget_key_state(key):
    _cool.pop(key, None)
    _verified.discard(key)


def mark_key(key, state):
    """Remember the result of a real key check ('ok' clears any cooldown)."""
    if state == "bad":
        _cool[key] = time.time() + BAD_COOLDOWN
        _verified.discard(key)
    elif state == "limit":
        _cool[key] = time.time() + LIMIT_COOLDOWN
        _verified.add(key)
    elif state == "ok":
        _cool.pop(key, None)
        _verified.add(key)
    else:
        _cool.pop(key, None)


def _with_keys(cfg, call):
    keys = split_keys(cfg.get("key", ""))
    if not keys:
        return call(cfg)
    if len(keys) == 1:
        return call({**cfg, "key": keys[0]})
    now = time.time()
    ready = [k for k in keys if _cool.get(k, 0) <= now]
    order = ready + [k for k in keys if k not in ready]
    last = None
    for k in order:
        try:
            return call({**cfg, "key": k})
        except LLMError as e:
            if e.status == 429:
                _cool[k] = time.time() + LIMIT_COOLDOWN
            elif e.status in (401, 403):
                _cool[k] = time.time() + BAD_COOLDOWN
            else:
                raise
            log.warning("API key %s…%s skipped (%s); trying next key", k[:4], k[-3:], e.status)
            last = e
    raise last


DEFAULT_MODELS = {
    "gemini": "gemini-2.5-flash",
    "groq": "llama-3.3-70b-versatile",
    "groq_vision": "meta-llama/llama-4-scout-17b-16e-instruct",
    "openrouter": "",            # empty / "auto" = pick a working FREE model from OpenRouter's live list
    "openai": "gpt-4o-mini",
    "ollama": "qwen2.5:1.5b",
}


def _providers_config():
    return {
        "gemini": {"key": env("GEMINI_API_KEY"), "model": env("GEMINI_MODEL", DEFAULT_MODELS["gemini"])},
        "groq": {"key": env("GROQ_API_KEY"), "model": env("GROQ_MODEL", DEFAULT_MODELS["groq"]),
                 "vision_model": env("GROQ_VISION_MODEL", DEFAULT_MODELS["groq_vision"]),
                 "base": "https://api.groq.com/openai/v1"},
        "openrouter": {"key": env("OPENROUTER_API_KEY"),
                       "model": env("OPENROUTER_MODEL", DEFAULT_MODELS["openrouter"]),
                       "base": "https://openrouter.ai/api/v1"},
        "openai": {"key": env("OPENAI_API_KEY"), "model": env("OPENAI_MODEL", DEFAULT_MODELS["openai"]),
                   "base": env("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")},
        "ollama": {"key": "ollama", "model": env("OLLAMA_MODEL", DEFAULT_MODELS["ollama"]),
                   "base": env("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/") + "/v1",
                   "enabled": env("OLLAMA_ENABLED", "0") in ("1", "true", "yes")},
    }


def configured_providers():
    cfg = _providers_config()
    order = ["gemini", "groq", "openrouter", "openai", "ollama"]
    out = []
    for name in order:
        c = cfg[name]
        if name == "ollama":
            if c["enabled"]:
                out.append(name)
        elif split_keys(c["key"]):
            out.append(name)
    preferred = env("AI_PROVIDER", "auto")
    if preferred in out:
        out.remove(preferred)
        out.insert(0, preferred)
    return out


def _safe(text):
    """Remove API keys from any text that is shown to the user or written to the log."""
    text = re.sub(r"([?&]key=)[^&\s'\"]+", r"\1***", str(text))
    text = re.sub(r"(AIza[A-Za-z0-9_-]{8})[A-Za-z0-9_-]+", r"\1***", text)
    text = re.sub(r"((?:gsk_|sk-or-v1-|sk-)[A-Za-z0-9_-]{4})[A-Za-z0-9_-]{8,}", r"\1***", text)
    return text


# ---------------- Automatic model selection / self-healing ----------------
# Providers retire models all the time (e.g. "gemini-2.0-flash is no longer available",
# "llama-3.3-70b ... :free is no longer free"). A model name that was saved in Settings must
# therefore never be able to break the app: when a provider says the model is gone, JARVIS
# reads the provider's live model list, picks a working model, remembers it and (through
# HEAL_HOOK) writes it back to the .env so Settings shows the model that really works.
MODELS_TTL = 600
MAX_MODEL_TRIES = 4
_models_cache = {}   # (provider, base, key-tail) -> (epoch, [model dicts])
_healed = {}         # (provider, field, configured-model) -> model that actually works
HEAL_HOOK = None     # callable(env_var, model) set by routes/api.py to persist the healed model
_ENV_VAR = {("gemini", "model"): "GEMINI_MODEL", ("groq", "model"): "GROQ_MODEL",
            ("groq", "vision_model"): "GROQ_VISION_MODEL", ("openrouter", "model"): "OPENROUTER_MODEL"}

_MODEL_WORDS = ("model_not_found", "model_decommissioned", "model_not_active", "decommissioned",
                "no longer available", "no longer free", "no longer supported", "not found",
                "does not exist", "not a valid model", "invalid model", "deprecated", "no endpoints found",
                "is not supported", "unsupported model", "not available", "do not have access",
                "does not have access", "not have access")

_PREFS = {
    "gemini": ["gemini-2.5-flash", "gemini-flash-latest", "gemini-2.5-flash-lite", "gemini-flash-lite-latest",
               "gemini-3-flash", "gemini-3-flash-preview", "gemini-2.0-flash-001", "gemini-2.0-flash"],
    "groq": ["llama-3.3-70b-versatile", "openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3-32b",
             "meta-llama/llama-4-maverick-17b-128e-instruct", "llama-3.1-8b-instant"],
    "groq_vision": ["meta-llama/llama-4-scout-17b-16e-instruct", "meta-llama/llama-4-maverick-17b-128e-instruct"],
    # OpenRouter: substring match, applied to FREE models only
    "openrouter": ["openrouter/free", "llama-3.3-70b-instruct", "gpt-oss-120b", "qwen3", "gemma-3",
                   "deepseek", "mistral", "glm", "kimi", "nemotron"],
    "openai": ["gpt-4o-mini", "gpt-4.1-mini", "gpt-5-mini", "gpt-4o", "gpt-4.1"],
}
_GEMINI_SKIP = ("embedding", "aqa", "imagen", "veo", "tts", "image", "live", "audio", "robotics",
                "computer-use", "learnlm", "gemma", "-exp", "deep-research", "customtools")
_GROQ_SKIP = ("whisper", "guard", "tts", "orpheus", "playai", "safeguard", "compound", "embed")
_OPENAI_SKIP = ("embedding", "whisper", "tts", "dall-e", "moderation", "audio", "realtime", "transcribe",
                "image", "search", "instruct", "codex", "computer-use", "davinci", "babbage")


def _model_problem(provider, e):
    """True when the error means 'this model name cannot be used' (so another model should be tried)."""
    st, raw = e.status, e.raw or str(e).lower()
    if st in (404, 410):
        return True
    if st in (400, 403) and "model" in raw and any(w in raw for w in _MODEL_WORDS):
        return True
    if provider == "openrouter":
        if st == 402:
            return True
        if st in (429, 502, 503) and any(w in raw for w in ("upstream", "provider returned error", "temporarily", "no endpoints")):
            return True
    return False


def _version_key(model_id):
    nums = re.findall(r"\d+(?:\.\d+)?", model_id)
    return tuple(float(n) for n in nums[:3]) or (0.0,)


def _http_get_models(url, **kw):
    r = requests.get(url, timeout=20, **kw)
    return r


def list_models(provider, cfg, force=False):
    """Live list of chat models this key can use: [{'id', 'free', 'ctx', 'vision'}]."""
    key = cfg.get("key", "")
    ck = (provider, cfg.get("base", ""), key[-8:])
    hit = _models_cache.get(ck)
    if hit and not force and time.time() - hit[0] < MODELS_TTL:
        return hit[1]
    out = []
    if provider == "gemini":
        token = None
        for _ in range(5):
            params = {"key": key, "pageSize": 1000}
            if token:
                params["pageToken"] = token
            r = _http_get_models("https://generativelanguage.googleapis.com/v1beta/models", params=params)
            if r.status_code != 200:
                raise _http_error("Gemini models", r)
            data = r.json()
            for m in data.get("models", []):
                mid = str(m.get("name", "")).replace("models/", "")
                if "generateContent" not in (m.get("supportedGenerationMethods") or []):
                    continue
                if not mid.startswith("gemini") or any(x in mid for x in _GEMINI_SKIP):
                    continue
                out.append({"id": mid, "free": None, "ctx": int(m.get("inputTokenLimit") or 0), "vision": True})
            token = data.get("nextPageToken")
            if not token:
                break
    else:
        r = _http_get_models(f"{cfg['base']}/models", headers={"Authorization": f"Bearer {key}"})
        if r.status_code != 200:
            raise _http_error(f"{provider} models", r)
        data = r.json()
        items = data.get("data", []) if isinstance(data, dict) else data
        for m in items if isinstance(items, list) else []:
            mid = str(m.get("id", "")) if isinstance(m, dict) else ""
            low = mid.lower()
            if not mid:
                continue
            if provider == "groq":
                if m.get("active") is False or any(x in low for x in _GROQ_SKIP):
                    continue
                out.append({"id": mid, "free": None, "ctx": int(m.get("context_window") or 0),
                            "vision": any(x in low for x in ("scout", "maverick", "vision"))})
            elif provider == "openrouter":
                arch = m.get("architecture") or {}
                outs, ins = arch.get("output_modalities"), arch.get("input_modalities")
                if outs and "text" not in outs:
                    continue
                if any(x in low for x in ("moderat", "guard", "embedding", "audio")):
                    continue
                pr = m.get("pricing") or {}
                try:
                    free = float(pr.get("prompt", 1)) == 0 and float(pr.get("completion", 1)) == 0
                except (TypeError, ValueError):
                    free = False
                free = free or low.endswith(":free") or low == "openrouter/free"
                out.append({"id": mid, "free": free, "ctx": int(m.get("context_length") or 0),
                            "vision": bool(ins and "image" in ins)})
            elif provider == "openai":
                if cfg.get("base", "").startswith("https://api.openai.com") and not (
                        re.match(r"^(gpt-|o\d|chatgpt)", low) and not any(x in low for x in _OPENAI_SKIP)):
                    continue
                out.append({"id": mid, "free": None, "ctx": 0, "vision": True})
            else:
                out.append({"id": mid, "free": None, "ctx": 0, "vision": True})
    _models_cache[ck] = (time.time(), out)
    return out


def _rank(provider, models, vision=False):
    """Best-first list of model ids from a live model list."""
    pool = list(models)
    if provider == "openrouter":
        pool = [m for m in pool if m["free"]]
    if vision:
        vis = [m for m in pool if m.get("vision")]
        pool = vis or pool
    ids = [m["id"] for m in pool]
    ctx = {m["id"]: m["ctx"] for m in pool}
    ranked = []

    def add(mid):
        if mid not in ranked:
            ranked.append(mid)

    prefs = _PREFS.get("groq_vision" if (vision and provider == "groq") else provider, [])
    for pref in prefs:
        if provider == "openrouter":
            for mid in sorted(ids, key=lambda i: -ctx[i]):
                if pref in mid.lower():
                    add(mid)
        elif pref in ids:
            add(pref)
    rest = [i for i in ids if i not in ranked]
    if provider == "gemini":
        rest.sort(key=lambda i: ("flash" not in i, "lite" in i, tuple(-v for v in _version_key(i)), i))
    else:
        rest.sort(key=lambda i: (-ctx.get(i, 0), i))
    return ranked + rest


def _as_model_error(e):
    """A 'model unusable' failure must not be mistaken for a bad API key by the key-rotation logic."""
    e.status = 404
    return e


def _persist(provider, field, model):
    var = _ENV_VAR.get((provider, field))
    if var and HEAL_HOOK:
        try:
            HEAL_HOOK(var, model)
        except Exception:  # never let bookkeeping break a chat request
            log.exception("could not persist healed model")


def _configured_model(provider, cfg, vision=False):
    field = "vision_model" if (vision and provider == "groq") else "model"
    configured = (cfg.get(field) or "").strip()
    if configured.lower() == "auto":
        configured = ""
    return field, configured, _healed.get((provider, field, configured)) or configured


def _with_model(provider, cfg, vision, call):
    """Run call(model). If the provider rejects the model, pick a working one from its live list."""
    field, configured, current = _configured_model(provider, cfg, vision)
    if provider == "ollama":
        return call(current or DEFAULT_MODELS["ollama"])
    first = None
    tried = []
    if current:
        try:
            return call(current)
        except LLMError as e:
            if not _model_problem(provider, e):
                raise
            first = e
            tried.append(current)
            log.warning("%s model %r unusable (%s) - looking for a working one", provider, current, _safe(e))
    try:
        cands = [m for m in _rank(provider, list_models(provider, cfg), vision) if m not in tried]
    except LLMError as e:
        raise first or e
    if not cands:
        if first:
            raise _as_model_error(first)
        raise LLMError(f"{provider}: কোনো উপযুক্ত মডেল পাওয়া যায়নি (মডেল তালিকা খালি)", status=404)
    last = first
    for m in cands[:MAX_MODEL_TRIES + (1 if provider == "openrouter" else 0)]:
        try:
            out = call(m)
        except LLMError as e:
            if _model_problem(provider, e):
                last = e
                continue
            raise
        _healed[(provider, field, configured)] = m
        if m != current:
            log.info("%s: switched model %r -> %r", provider, current or "auto", m)
            _persist(provider, field, m)
        return out
    raise _as_model_error(last)


def _current_model(provider, cfg):
    _f, _c, cur = _configured_model(provider, cfg)
    return cur or "auto"


def status():
    cfg = _providers_config()
    provs = configured_providers()
    return {
        "active": provs[0] if provs else None,
        "configured": provs,
        "models": {p: _current_model(p, cfg[p]) for p in provs},
    }


# ---------------- Gemini ----------------
def _gemini_chat(messages, images, temperature, cfg):
    system_text = "\n".join(m["content"] for m in messages if m["role"] == "system")
    contents = []
    for m in messages:
        if m["role"] == "system":
            continue
        role = "model" if m["role"] == "assistant" else "user"
        contents.append({"role": role, "parts": [{"text": m["content"]}]})
    if not contents:
        contents.append({"role": "user", "parts": [{"text": "Hello"}]})
    if images:
        for mime, b64 in images:
            contents[-1]["parts"].append({"inline_data": {"mime_type": mime, "data": b64}})
    body = {"contents": contents, "generationConfig": {"temperature": temperature}}
    if system_text:
        body["systemInstruction"] = {"parts": [{"text": system_text}]}
    model = str(cfg["model"]).replace("models/", "").strip()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{quote(model, safe='-._')}:generateContent"
    r = requests.post(url, params={"key": cfg["key"]}, json=body, timeout=TIMEOUT)
    if r.status_code != 200:
        e = _http_error("Gemini", r)
        if r.status_code == 400 and ("api key not valid" in e.raw or "api_key_invalid" in e.raw):
            e.status = 401
        raise e
    data = r.json()
    try:
        parts = data["candidates"][0]["content"]["parts"]
        return "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
    except (KeyError, IndexError, TypeError):
        block = (data.get("promptFeedback") or {}).get("blockReason") if isinstance(data, dict) else None
        raise LLMError(f"Gemini উত্তর দেয়নি{' (blocked: ' + block + ')' if block else ''}: {_safe(str(data))[:200]}")


# ------------- OpenAI-compatible (Groq, OpenRouter, OpenAI, Ollama) -------------
_THINK = re.compile(r"<think>.*?</think>", re.S | re.I)


def _openai_chat(messages, images, temperature, cfg, provider):
    msgs = [dict(m) for m in messages]
    model = cfg["model"]
    if images:
        if provider == "groq":
            model = cfg.get("vision_model", model)
        last = msgs[-1]
        parts = [{"type": "text", "text": last["content"]}]
        for mime, b64 in images:
            parts.append({"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}})
        last["content"] = parts
    headers = {"Authorization": f"Bearer {cfg['key']}", "Content-Type": "application/json"}
    if provider == "openrouter":
        headers["HTTP-Referer"] = "http://localhost"
        headers["X-Title"] = "eLu JaRViS"
    r = requests.post(f"{cfg['base']}/chat/completions", headers=headers,
                      json={"model": model, "messages": msgs, "temperature": temperature},
                      timeout=TIMEOUT * (3 if provider == "ollama" else 1))
    if r.status_code != 200:
        raise _http_error(provider, r)
    data = r.json()
    try:
        content = data["choices"][0]["message"]["content"]
        if isinstance(content, list):  # some servers return a list of content parts
            content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
        return _THINK.sub("", content or "").strip()
    except (KeyError, IndexError, TypeError):
        err = data.get("error") if isinstance(data, dict) else None
        if isinstance(err, dict):  # OpenRouter sometimes answers HTTP 200 with an error object
            code = err.get("code")
            raise LLMError(f"{provider} {code or ''}: {str(err.get('message', ''))[:200]}",
                           status=code if isinstance(code, int) else None, raw=str(err).lower())
        raise LLMError(f"{provider} উত্তর দেয়নি: {_safe(str(data))[:200]}")


def _call_provider(name, pcfg, messages, images, temperature):
    """One provider: key rotation (outer) x model self-healing (inner)."""
    vision = bool(images)
    if name == "gemini":
        return _with_keys(pcfg, lambda c: _with_model(
            name, c, vision, lambda m: _gemini_chat(messages, images, temperature, {**c, "model": m})))
    field = "vision_model" if (vision and name == "groq") else "model"
    return _with_keys(pcfg, lambda c: _with_model(
        name, c, vision, lambda m: _openai_chat(messages, images, temperature, {**c, field: m}, name)))


def _explain(e):
    if isinstance(e, requests.RequestException):
        return "সংযোগ ব্যর্থ (ইন্টারনেট/টাইমআউট): " + _safe(e.__class__.__name__)
    return _safe(e)


def chat(messages, images=None, temperature=0.6, provider=None):
    """
    messages: [{"role": "system"|"user"|"assistant", "content": str}]
    images:   [(mime_type, base64_string)]  (optional, for vision)
    Returns (text, provider_used)
    """
    cfg = _providers_config()
    order = [provider] if provider else configured_providers()
    if not order:
        raise LLMError(
            "কোনো AI API Key সেট করা নেই। Settings > AI Provider থেকে একটি FREE Gemini বা Groq key দিন "
            "(README দেখুন)।"
        )
    errors = []
    for name in order:
        try:
            return _call_provider(name, cfg[name], messages, images, temperature), name
        except (LLMError, requests.RequestException) as e:
            log.warning("provider %s failed: %s", name, _safe(e))
            errors.append(f"• {name}: {_explain(e)}")
    raise LLMError("সব AI provider ব্যর্থ হয়েছে:\n" + "\n".join(errors))


def diagnose():
    """Test every configured provider on its own. Returns [{provider, ok, model, ms, reply|error}]."""
    cfg = _providers_config()
    out = []
    for name in configured_providers():
        t0 = time.time()
        try:
            text = _call_provider(name, cfg[name], [{"role": "user", "content": "Reply with exactly: JARVIS online"}], None, 0)
            out.append({"provider": name, "ok": True, "model": _current_model(name, cfg[name]),
                        "ms": int((time.time() - t0) * 1000), "reply": text[:80]})
        except (LLMError, requests.RequestException) as e:
            out.append({"provider": name, "ok": False, "ms": int((time.time() - t0) * 1000), "error": _explain(e)})
    return out


def models_for(provider):
    """Models usable with the first working key of a provider (for the Settings model picker)."""
    if provider not in KEY_PROVIDERS:
        raise LLMError("অজানা provider")
    cfg = _providers_config()[provider]
    keys = split_keys(cfg.get("key", ""))
    if not keys:
        raise LLMError("আগে এই provider-এর API key যোগ করুন")
    last = None
    for k in keys:
        try:
            models = list_models(provider, {**cfg, "key": k}, force=True)
            ranked = _rank(provider, models)
            return {"models": ranked, "recommended": ranked[0] if ranked else "",
                    "current": _current_model(provider, cfg)}
        except (LLMError, requests.RequestException) as e:
            last = e
    raise LLMError(f"মডেল তালিকা আনা যায়নি: {_explain(last)}")


def ask(prompt: str, system: str = None, **kw) -> str:
    msgs = []
    if system:
        msgs.append({"role": "system", "content": system})
    msgs.append({"role": "user", "content": prompt})
    return chat(msgs, **kw)[0]


def vision(prompt: str, image_bytes: bytes, mime: str = "image/jpeg", system: str = None) -> str:
    b64 = base64.b64encode(image_bytes).decode()
    msgs = []
    if system:
        msgs.append({"role": "system", "content": system})
    msgs.append({"role": "user", "content": prompt})
    cfg = _providers_config()
    # Only providers known to support images
    vision_capable = [p for p in configured_providers() if p in ("gemini", "groq", "openai", "openrouter")]
    if not vision_capable:
        raise LLMError("ছবি বিশ্লেষণের জন্য Gemini (FREE) বা Groq key প্রয়োজন।")
    errors = []
    for p in vision_capable:
        try:
            return _call_provider(p, cfg[p], msgs, [(mime, b64)], 0.3)
        except (LLMError, requests.RequestException) as e:
            log.warning("vision provider %s failed: %s", p, _safe(e))
            errors.append(f"• {p}: {_explain(e)}")
    raise LLMError("ছবি বিশ্লেষণ ব্যর্থ:\n" + "\n".join(errors))


def transcribe(audio_bytes: bytes, filename: str = "audio.m4a", language: str = None) -> str:
    """Speech-to-text for audio/video files. Uses Groq Whisper (free) or Gemini or OpenAI."""
    cfg = _providers_config()
    if split_keys(cfg["groq"]["key"]) or split_keys(cfg["openai"]["key"]):
        prov = "groq" if split_keys(cfg["groq"]["key"]) else "openai"
        base = cfg[prov]["base"]
        if prov == "groq":
            wanted = env("GROQ_WHISPER_MODEL", "whisper-large-v3")
            models = [m for m in dict.fromkeys([wanted, "whisper-large-v3-turbo", "whisper-large-v3"]) if m]
        else:
            models = ["whisper-1"]

        def _stt(c):
            last = None
            for model in models:
                data = {"model": model}
                if language:
                    data["language"] = language
                r = requests.post(f"{base}/audio/transcriptions",
                                  headers={"Authorization": f"Bearer {c['key']}"},
                                  files={"file": (filename, audio_bytes)}, data=data, timeout=180)
                if r.status_code == 200:
                    return r.json().get("text", "").strip()
                last = _http_error("Transcription", r)
                if not _model_problem(prov, last):
                    raise last
            raise _as_model_error(last)

        try:
            return _with_keys(cfg[prov], _stt)
        except (LLMError, requests.RequestException):
            if not split_keys(cfg["gemini"]["key"]):
                raise
    if split_keys(cfg["gemini"]["key"]):
        mime = "audio/mpeg"
        low = filename.lower()
        for ext, m in ((".wav", "audio/wav"), (".m4a", "audio/mp4"), (".ogg", "audio/ogg"),
                       (".webm", "audio/webm"), (".mp3", "audio/mpeg"), (".aac", "audio/aac")):
            if low.endswith(ext):
                mime = m
        msgs = [{"role": "user", "content": "এই অডিওটির হুবহু ট্রান্সক্রিপ্ট লিখুন (যে ভাষায় বলা হয়েছে সেই ভাষায়)। শুধু ট্রান্সক্রিপ্ট দিন।"}]
        return _call_provider("gemini", cfg["gemini"], msgs, [(mime, base64.b64encode(audio_bytes).decode())], 0.0)
    raise LLMError("অডিও থেকে লেখা বের করতে Groq (FREE) বা Gemini key প্রয়োজন।")


# ---------------- Key helpers used by Settings > AI Provider ----------------
KEY_PROVIDERS = {  # id -> (env var, display name)
    "groq": ("GROQ_API_KEY", "Groq"),
    "gemini": ("GEMINI_API_KEY", "Google AI Studio"),
    "openrouter": ("OPENROUTER_API_KEY", "OpenRouter"),
    "openai": ("OPENAI_API_KEY", "OpenAI"),
}
_FORMATS = (
    ("groq", re.compile(r"^gsk_[A-Za-z0-9]{20,}$")),
    ("gemini", re.compile(r"^AIza[A-Za-z0-9_-]{30,}$")),
    ("openrouter", re.compile(r"^sk-or-[A-Za-z0-9_-]{20,}$")),
    ("openai", re.compile(r"^sk-(?!or-|ant-)[A-Za-z0-9_-]{20,}$")),
)


def detect_provider(key):
    """Provider id from the key's format, 'anthropic' for sk-ant-, else None."""
    for pid, rx in _FORMATS:
        if rx.match(key):
            return pid
    return "anthropic" if key.startswith("sk-ant-") else None


def verify_key(pid, key):
    """Real call to the provider's model-list endpoint. Returns (state, message);
    state: ok | limit | bad | net | unk."""
    try:
        if pid == "gemini":
            r = requests.get("https://generativelanguage.googleapis.com/v1beta/models",
                             params={"key": key, "pageSize": 1}, timeout=15)
        elif pid == "openrouter":
            # /models is public (any key "works"); /auth/key really checks the key
            r = requests.get("https://openrouter.ai/api/v1/auth/key",
                             headers={"Authorization": f"Bearer {key}"}, timeout=15)
        else:
            base = _providers_config()[pid]["base"]
            r = requests.get(f"{base}/models", headers={"Authorization": f"Bearer {key}"}, timeout=15)
    except requests.RequestException:
        return "net", "সংযোগ হয়নি (ইন্টারনেট চেক করুন)"
    if r.status_code == 200:
        return "ok", ""
    if r.status_code == 429:
        return "limit", "কী ঠিক আছে, তবে এখন সীমা পার"
    if r.status_code in (400, 401, 403):
        return "bad", f"কী ভুল বা বাতিল ({r.status_code})"
    return "unk", f"সার্ভার ত্রুটি {r.status_code}"
