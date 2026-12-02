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
"""
import base64
import logging
import re
import time

import requests

from ..config import env

log = logging.getLogger("jarvis.llm")
TIMEOUT = 90


class LLMError(Exception):
    def __init__(self, msg="", status=None):
        super().__init__(msg)
        self.status = status  # HTTP status when the failure came from a provider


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


def _providers_config():
    return {
        "gemini": {"key": env("GEMINI_API_KEY"), "model": env("GEMINI_MODEL", "gemini-2.0-flash")},
        "groq": {"key": env("GROQ_API_KEY"), "model": env("GROQ_MODEL", "llama-3.3-70b-versatile"),
                 "vision_model": env("GROQ_VISION_MODEL", "meta-llama/llama-4-scout-17b-16e-instruct"),
                 "base": "https://api.groq.com/openai/v1"},
        "openrouter": {"key": env("OPENROUTER_API_KEY"),
                       "model": env("OPENROUTER_MODEL", "meta-llama/llama-3.3-70b-instruct:free"),
                       "base": "https://openrouter.ai/api/v1"},
        "openai": {"key": env("OPENAI_API_KEY"), "model": env("OPENAI_MODEL", "gpt-4o-mini"),
                   "base": env("OPENAI_BASE_URL", "https://api.openai.com/v1")},
        "ollama": {"key": "ollama", "model": env("OLLAMA_MODEL", "qwen2.5:1.5b"),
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
        elif c["key"]:
            out.append(name)
    preferred = env("AI_PROVIDER", "auto")
    if preferred in out:
        out.remove(preferred)
        out.insert(0, preferred)
    return out


def status():
    cfg = _providers_config()
    provs = configured_providers()
    return {
        "active": provs[0] if provs else None,
        "configured": provs,
        "models": {p: cfg[p]["model"] for p in provs},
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
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{cfg['model']}:generateContent"
    r = requests.post(url, params={"key": cfg["key"]}, json=body, timeout=TIMEOUT)
    if r.status_code != 200:
        st = 401 if r.status_code == 400 and "API key not valid" in r.text else r.status_code
        raise LLMError(f"Gemini error {r.status_code}: {r.text[:300]}", status=st)
    data = r.json()
    try:
        parts = data["candidates"][0]["content"]["parts"]
        return "".join(p.get("text", "") for p in parts).strip()
    except (KeyError, IndexError):
        raise LLMError(f"Gemini empty response: {str(data)[:300]}")


# ------------- OpenAI-compatible (Groq, OpenRouter, OpenAI, Ollama) -------------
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
        raise LLMError(f"{provider} error {r.status_code}: {r.text[:300]}", status=r.status_code)
    data = r.json()
    try:
        return (data["choices"][0]["message"]["content"] or "").strip()
    except (KeyError, IndexError):
        raise LLMError(f"{provider} empty response: {str(data)[:300]}")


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
            if name == "gemini":
                return _with_keys(cfg[name], lambda c: _gemini_chat(messages, images, temperature, c)), name
            return _with_keys(cfg[name], lambda c: _openai_chat(messages, images, temperature, c, name)), name
        except (LLMError, requests.RequestException) as e:
            log.warning("provider %s failed: %s", name, e)
            errors.append(f"{name}: {e}")
    raise LLMError("সব AI provider ব্যর্থ হয়েছে -> " + " | ".join(errors))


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
            if p == "gemini":
                return _with_keys(cfg[p], lambda c: _gemini_chat(msgs, [(mime, b64)], 0.3, c))
            return _with_keys(cfg[p], lambda c, p=p: _openai_chat(msgs, [(mime, b64)], 0.3, c, p))
        except (LLMError, requests.RequestException) as e:
            errors.append(f"{p}: {e}")
    raise LLMError(" | ".join(errors))


def transcribe(audio_bytes: bytes, filename: str = "audio.m4a", language: str = None) -> str:
    """Speech-to-text for audio/video files. Uses Groq Whisper (free) or Gemini or OpenAI."""
    cfg = _providers_config()
    if cfg["groq"]["key"] or cfg["openai"]["key"]:
        prov = "groq" if cfg["groq"]["key"] else "openai"
        base = cfg[prov]["base"]
        model = env("GROQ_WHISPER_MODEL", "whisper-large-v3") if prov == "groq" else "whisper-1"
        data = {"model": model}
        if language:
            data["language"] = language

        def _stt(c):
            r = requests.post(f"{base}/audio/transcriptions",
                              headers={"Authorization": f"Bearer {c['key']}"},
                              files={"file": (filename, audio_bytes)}, data=data, timeout=180)
            if r.status_code == 200:
                return r.json().get("text", "").strip()
            raise LLMError(f"Transcription error {r.status_code}: {r.text[:300]}", status=r.status_code)

        try:
            return _with_keys(cfg[prov], _stt)
        except LLMError:
            if not cfg["gemini"]["key"]:
                raise
    if cfg["gemini"]["key"]:
        mime = "audio/mpeg"
        low = filename.lower()
        for ext, m in ((".wav", "audio/wav"), (".m4a", "audio/mp4"), (".ogg", "audio/ogg"),
                       (".webm", "audio/webm"), (".mp3", "audio/mpeg"), (".aac", "audio/aac")):
            if low.endswith(ext):
                mime = m
        msgs = [{"role": "user", "content": "এই অডিওটির হুবহু ট্রান্সক্রিপ্ট লিখুন (যে ভাষায় বলা হয়েছে সেই ভাষায়)। শুধু ট্রান্সক্রিপ্ট দিন।"}]
        return _with_keys(cfg["gemini"], lambda c: _gemini_chat(msgs, [(mime, base64.b64encode(audio_bytes).decode())], 0.0, c))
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
