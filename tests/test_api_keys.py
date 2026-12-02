"""Settings > AI Provider: multi-key storage, verification and automatic key rotation."""
import os
import unittest
from unittest import mock

from tests import _env  # noqa: F401
from backend.app import create_app
from backend.services import llm

GROQ1 = "gsk_" + "a" * 30
GROQ2 = "gsk_" + "b" * 30
GEM1 = "AIza" + "c" * 35


class Resp:
    def __init__(self, status=200, text="{}", js=None):
        self.status_code, self.text, self._js = status, text, js or {}

    def json(self):
        return self._js


class KeyEndpointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app(start_scheduler=False)
        cls.app.testing = True
        cls.c = cls.app.test_client()
        if cls.c.get("/api/health").get_json()["setup_needed"]:
            assert cls.c.post("/api/auth/setup", json={"username": "tester", "password": "1234"}).get_json()["ok"]

    def setUp(self):
        for k in ("GROQ_API_KEY", "GEMINI_API_KEY", "OPENROUTER_API_KEY", "OPENAI_API_KEY"):
            os.environ[k] = ""
        llm._cool.clear()
        llm._verified.clear()

    def add(self, provider, keys, status=200):
        with mock.patch("backend.services.llm.requests.get", return_value=Resp(status)):
            return self.c.post("/api/settings/keys", json={"action": "add", "provider": provider, "keys": keys}).get_json()

    def test_add_multiple_keys_and_autoroute_by_format(self):
        r = self.add("groq", f"{GROQ1}\n{GROQ2}\n{GEM1}")
        self.assertTrue(r["ok"])
        self.assertEqual(r["added"], 3)
        self.assertEqual(r["keys"]["groq"]["count"], 2)
        self.assertEqual(r["keys"]["gemini"]["count"], 1)  # Gemini key pasted in Groq card goes to Gemini
        self.assertEqual(os.environ["GROQ_API_KEY"], f"{GROQ1},{GROQ2}")
        self.assertNotIn(GROQ1, str(r["keys"]))  # full keys are never returned
        self.assertIn("groq", r["ai"]["configured"])

    def test_invalid_key_is_rejected_and_duplicates_skipped(self):
        r = self.add("groq", GROQ1, status=401)
        self.assertEqual(r["added"], 0)
        self.assertEqual(os.environ["GROQ_API_KEY"], "")
        self.add("groq", GROQ1)
        r = self.add("groq", GROQ1)
        self.assertEqual(r["added"], 0)
        self.assertTrue(any("আগেই" in m for m in r["messages"]))

    def test_unknown_format_and_anthropic_rejected(self):
        r = self.add("groq", "hello-world\nsk-ant-" + "x" * 30)
        self.assertEqual(r["added"], 0)
        self.assertEqual(len(r["messages"]), 2)

    def test_delete_clear_and_get(self):
        self.add("groq", f"{GROQ1}\n{GROQ2}")
        r = self.c.post("/api/settings/keys", json={"action": "delete", "provider": "groq", "index": 0}).get_json()
        self.assertEqual(r["keys"]["groq"]["count"], 1)
        self.assertEqual(os.environ["GROQ_API_KEY"], GROQ2)
        r = self.c.post("/api/settings/keys", json={"action": "clear", "provider": "groq"}).get_json()
        self.assertEqual(r["keys"]["groq"]["count"], 0)
        self.assertEqual(self.c.get("/api/settings/keys").get_json()["keys"]["groq"]["count"], 0)

    def test_test_endpoint_marks_state(self):
        self.add("groq", f"{GROQ1}\n{GROQ2}")
        with mock.patch("backend.services.llm.requests.get", side_effect=[Resp(200), Resp(401)]):
            r = self.c.post("/api/settings/keys/test", json={"provider": "groq"}).get_json()
        self.assertEqual((r["working"], r["total"]), (1, 2))
        self.assertEqual([k["state"] for k in r["keys"]["groq"]["keys"]], ["ok", "bad"])

    def test_requires_login_and_unknown_provider(self):
        self.assertEqual(self.app.test_client().post("/api/settings/keys", json={}).status_code, 401)
        self.assertEqual(self.c.post("/api/settings/keys", json={"provider": "nope"}).status_code, 400)

    def test_settings_still_returns_env_and_keys(self):
        s = self.c.get("/api/settings").get_json()
        self.assertIn("GROQ_API_KEY", s["env"])
        self.assertIn("groq", s["keys"])


class RotationTests(unittest.TestCase):
    def setUp(self):
        llm._cool.clear()
        os.environ["GROQ_API_KEY"] = f"{GROQ1},{GROQ2}"
        os.environ["GEMINI_API_KEY"] = ""
        os.environ["AI_PROVIDER"] = "groq"

    def tearDown(self):
        os.environ["GROQ_API_KEY"] = ""
        os.environ["AI_PROVIDER"] = "auto"

    def _post(self, limited_key):
        used = []

        def fake(url, headers=None, json=None, timeout=None, **kw):
            k = headers["Authorization"].split()[1]
            used.append(k)
            if k == limited_key:
                return Resp(429, "rate limit")
            return Resp(200, js={"choices": [{"message": {"content": "hi"}}]})
        return used, fake

    def test_moves_to_next_key_on_429_and_remembers(self):
        used, fake = self._post(GROQ1)
        with mock.patch("backend.services.llm.requests.post", side_effect=fake):
            text, prov = llm.chat([{"role": "user", "content": "x"}])
            self.assertEqual((text, prov), ("hi", "groq"))
            self.assertEqual(used, [GROQ1, GROQ2])
            llm.chat([{"role": "user", "content": "x"}])
            self.assertEqual(used[2:], [GROQ2])  # exhausted key is skipped while cooling down
        self.assertEqual(llm.key_state(GROQ1), "limit")

    def test_bad_key_skipped_and_all_keys_failed_raises(self):
        with mock.patch("backend.services.llm.requests.post", return_value=Resp(401, "bad")):
            with self.assertRaises(llm.LLMError):
                llm.chat([{"role": "user", "content": "x"}])
        self.assertEqual(llm.key_state(GROQ1), "bad")

    def test_single_key_behaves_as_before(self):
        os.environ["GROQ_API_KEY"] = GROQ1 + ","  # stray comma tolerated
        used, fake = self._post("none")
        with mock.patch("backend.services.llm.requests.post", side_effect=fake):
            llm.chat([{"role": "user", "content": "x"}])
        self.assertEqual(used, [GROQ1])


if __name__ == "__main__":
    unittest.main()
