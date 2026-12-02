"""LLM model self-healing: retired / not-free / inaccessible model names must never break chat.

These tests reproduce the exact errors seen in the app (Gemini 404, Groq model_not_found,
OpenRouter 404 'no longer free') with a fake HTTP layer - no network and no real keys needed.
"""
import json
import unittest
from unittest import mock

from . import _env  # noqa: F401  (isolated data dir, must be imported first)
from backend.services import llm


class FakeResp:
    def __init__(self, status, payload):
        self.status_code = status
        self._payload = payload
        self.text = payload if isinstance(payload, str) else json.dumps(payload)

    def json(self):
        if isinstance(self._payload, str):
            raise ValueError("not json")
        return self._payload


GEMINI_LIST = {"models": [
    {"name": "models/gemini-2.5-flash", "supportedGenerationMethods": ["generateContent"], "inputTokenLimit": 1048576},
    {"name": "models/gemini-2.5-flash-lite", "supportedGenerationMethods": ["generateContent"], "inputTokenLimit": 1048576},
    {"name": "models/text-embedding-004", "supportedGenerationMethods": ["embedContent"]},
    {"name": "models/gemma-3-27b-it", "supportedGenerationMethods": ["generateContent"]},
    {"name": "models/gemini-2.0-flash-exp", "supportedGenerationMethods": ["generateContent"]},
]}
GROQ_LIST = {"data": [
    {"id": "whisper-large-v3", "active": True, "context_window": 448},
    {"id": "llama-3.3-70b-versatile", "active": True, "context_window": 131072},
    {"id": "openai/gpt-oss-120b", "active": True, "context_window": 131072},
    {"id": "llama-3.1-8b-instant", "active": True, "context_window": 131072},
    {"id": "meta-llama/llama-guard-4-12b", "active": True, "context_window": 131072},
]}
OPENROUTER_LIST = {"data": [
    {"id": "meta-llama/llama-3.3-70b-instruct", "context_length": 131072,
     "pricing": {"prompt": "0.0000001", "completion": "0.0000003"}, "architecture": {"output_modalities": ["text"]}},
    {"id": "openai/gpt-oss-120b:free", "context_length": 131072,
     "pricing": {"prompt": "0", "completion": "0"}, "architecture": {"output_modalities": ["text"]}},
    {"id": "some/dead-model:free", "context_length": 8000,
     "pricing": {"prompt": "0", "completion": "0"}, "architecture": {"output_modalities": ["text"]}},
    {"id": "google/gemini-image:free", "context_length": 8000,
     "pricing": {"prompt": "0", "completion": "0"}, "architecture": {"output_modalities": ["image"]}},
]}


def chat_ok(text="JARVIS online"):
    return FakeResp(200, {"choices": [{"message": {"content": text}}]})


class Net:
    """Fake requests.get/post that records every model a chat request was sent with."""

    def __init__(self, gemini_ok=(), groq_ok=(), openrouter_ok=()):
        self.gemini_ok, self.groq_ok, self.openrouter_ok = set(gemini_ok), set(groq_ok), set(openrouter_ok)
        self.calls = []

    def get(self, url, **kw):
        if "generativelanguage" in url:
            return FakeResp(200, GEMINI_LIST)
        if "groq.com" in url:
            return FakeResp(200, GROQ_LIST)
        if "openrouter.ai" in url and url.endswith("/models"):
            return FakeResp(200, OPENROUTER_LIST)
        return FakeResp(404, {"error": {"message": "nope"}})

    def post(self, url, **kw):
        if "generativelanguage" in url:
            model = url.split("/models/")[1].split(":")[0]
            self.calls.append(("gemini", model))
            if model in self.gemini_ok:
                return FakeResp(200, {"candidates": [{"content": {"parts": [{"text": "JARVIS online"}]}}]})
            return FakeResp(404, {"error": {"code": 404, "status": "NOT_FOUND", "message":
                                            f"This model models/{model} is no longer available to new users. "
                                            "Please update your code to use models/gemini-2.5-flash"}})
        model = kw["json"]["model"]
        if "groq.com" in url:
            self.calls.append(("groq", model))
            if model in self.groq_ok:
                return chat_ok()
            return FakeResp(404, {"error": {"message": f"The model `{model}` does not exist or you do not have access to it.",
                                            "type": "invalid_request_error", "code": "model_not_found"}})
        if "openrouter.ai" in url:
            self.calls.append(("openrouter", model))
            if model in self.openrouter_ok:
                return chat_ok()
            return FakeResp(404, {"error": {"message": "This model is no longer free. The paid version is "
                                            "available now - use this slug instead: meta-llama/llama-3.3-70b-instruct",
                                            "code": 404}})
        return FakeResp(500, "boom")


class ModelHealingTests(unittest.TestCase):
    def setUp(self):
        llm._healed.clear()
        llm._models_cache.clear()
        llm._cool.clear()
        self.saved = {}
        llm.HEAL_HOOK = lambda var, model: self.saved.__setitem__(var, model)
        self.env = mock.patch.dict("os.environ", {
            "GEMINI_API_KEY": "AIza" + "x" * 35, "GEMINI_MODEL": "gemini-2.0-flash",
            "GROQ_API_KEY": "gsk_" + "y" * 40, "GROQ_MODEL": "llama-3.3-70b-versatile",
            "OPENROUTER_API_KEY": "sk-or-v1-" + "z" * 40,
            "OPENROUTER_MODEL": "meta-llama/llama-3.3-70b-instruct:free",
            "OPENAI_API_KEY": "", "OLLAMA_ENABLED": "0", "AI_PROVIDER": "auto"})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        llm.HEAL_HOOK = None

    def run_chat(self, net, provider=None):
        with mock.patch.object(llm.requests, "get", net.get), mock.patch.object(llm.requests, "post", net.post):
            return llm.chat([{"role": "user", "content": "hi"}], provider=provider)

    def test_gemini_retired_model_is_replaced(self):
        net = Net(gemini_ok={"gemini-2.5-flash"})
        text, prov = self.run_chat(net, "gemini")
        self.assertEqual((text, prov), ("JARVIS online", "gemini"))
        self.assertEqual(net.calls, [("gemini", "gemini-2.0-flash"), ("gemini", "gemini-2.5-flash")])
        self.assertEqual(self.saved["GEMINI_MODEL"], "gemini-2.5-flash")

    def test_healed_model_is_remembered_no_second_failure(self):
        net = Net(gemini_ok={"gemini-2.5-flash"})
        self.run_chat(net, "gemini")
        net.calls.clear()
        self.run_chat(net, "gemini")
        self.assertEqual(net.calls, [("gemini", "gemini-2.5-flash")])

    def test_groq_model_not_found_picks_working_model(self):
        net = Net(groq_ok={"openai/gpt-oss-120b"})
        text, prov = self.run_chat(net, "groq")
        self.assertEqual(prov, "groq")
        self.assertEqual(net.calls[-1], ("groq", "openai/gpt-oss-120b"))
        self.assertNotIn(("groq", "whisper-large-v3"), net.calls)          # speech model never used for chat
        self.assertNotIn(("groq", "meta-llama/llama-guard-4-12b"), net.calls)  # guard model never used for chat
        self.assertEqual(self.saved["GROQ_MODEL"], "openai/gpt-oss-120b")

    def test_openrouter_no_longer_free_switches_to_a_free_model_only(self):
        net = Net(openrouter_ok={"openai/gpt-oss-120b:free"})
        self.run_chat(net, "openrouter")
        sent = [m for _p, m in net.calls]
        self.assertEqual(sent[-1], "openai/gpt-oss-120b:free")
        self.assertNotIn("meta-llama/llama-3.3-70b-instruct", sent)   # paid slug is never auto-picked
        self.assertNotIn("google/gemini-image:free", sent)            # image-only model skipped

    def test_openrouter_empty_model_means_auto(self):
        with mock.patch.dict("os.environ", {"OPENROUTER_MODEL": ""}):
            net = Net(openrouter_ok={"openai/gpt-oss-120b:free"})
            text, _ = self.run_chat(net, "openrouter")
            self.assertEqual(text, "JARVIS online")

    def test_all_providers_failing_gives_short_readable_error_without_keys(self):
        net = Net()  # nothing works anywhere
        with self.assertRaises(llm.LLMError) as cm:
            self.run_chat(net)
        msg = str(cm.exception)
        for name in ("gemini", "groq", "openrouter"):
            self.assertIn(name, msg)
        self.assertNotIn("x" * 20, msg)
        self.assertNotIn("sk-or-v1-zzzz", msg)
        self.assertLess(len(msg), 1500)

    def test_auto_falls_through_to_next_provider(self):
        net = Net(groq_ok={"llama-3.3-70b-versatile"})
        text, prov = self.run_chat(net)
        self.assertEqual(prov, "groq")

    def test_model_error_does_not_blacklist_the_key(self):
        net = Net()
        with self.assertRaises(llm.LLMError):
            self.run_chat(net, "groq")
        key = "gsk_" + "y" * 40
        self.assertIsNone(llm.key_state(key))   # still usable; only the model was wrong

    def test_real_bad_key_is_still_detected(self):
        def post(url, **kw):
            return FakeResp(401, {"error": {"message": "Invalid API Key", "code": "invalid_api_key"}})
        with mock.patch.object(llm.requests, "post", post), self.assertRaises(llm.LLMError) as cm:
            llm.chat([{"role": "user", "content": "hi"}], provider="groq")
        self.assertIn("401", str(cm.exception))   # chat() summarises per-provider errors

    def test_secrets_are_scrubbed(self):
        txt = "https://x/y?key=AIzaSyABCDEFGHIJKLMNOPQRSTUVWXYZ012345&a=1 and sk-or-v1-0123456789abcdef0123"
        out = llm._safe(txt)
        self.assertNotIn("ABCDEFGHIJKLMNOP", out)
        self.assertNotIn("0123456789abcdef0123", out)

    def test_diagnose_reports_each_provider(self):
        net = Net(gemini_ok={"gemini-2.5-flash"}, groq_ok=set(), openrouter_ok={"openai/gpt-oss-120b:free"})
        with mock.patch.object(llm.requests, "get", net.get), mock.patch.object(llm.requests, "post", net.post):
            res = llm.diagnose()
        by = {r["provider"]: r for r in res}
        self.assertTrue(by["gemini"]["ok"])
        self.assertEqual(by["gemini"]["model"], "gemini-2.5-flash")
        self.assertFalse(by["groq"]["ok"])
        self.assertTrue(by["openrouter"]["ok"])

    def test_models_for_lists_ranked_models(self):
        net = Net()
        with mock.patch.object(llm.requests, "get", net.get):
            res = llm.models_for("gemini")
        self.assertEqual(res["recommended"], "gemini-2.5-flash")
        self.assertNotIn("text-embedding-004", res["models"])
        self.assertNotIn("gemma-3-27b-it", res["models"])


if __name__ == "__main__":
    unittest.main()
