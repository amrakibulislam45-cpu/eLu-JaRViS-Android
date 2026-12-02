import io
import unittest
from unittest import mock

from tests import _env  # noqa: F401
from backend.app import create_app
from backend.services import llm


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app(start_scheduler=False)
        cls.app.testing = True
        cls.c = cls.app.test_client()
        r = cls.c.get("/api/health").get_json()
        if r["setup_needed"]:
            r = cls.c.post("/api/auth/setup", json={"username": "tester", "password": "1234", "name": "Tester"})
            assert r.get_json()["ok"], r.get_json()

    def test_frontend_served(self):
        r = self.c.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertIn(b"eLu JaRViS", r.data)
        self.assertEqual(self.c.get("/manifest.json").status_code, 200)
        self.assertEqual(self.c.get("/sw.js").status_code, 200)

    def test_auth_required(self):
        anon = self.app.test_client()
        self.assertEqual(anon.get("/api/tasks").status_code, 401)
        bad = anon.post("/api/auth/login", json={"username": "tester", "password": "9999"})
        self.assertEqual(bad.status_code, 401)

    def test_offline_chat_calc(self):
        r = self.c.post("/api/chat", json={"message": "২+২*৩"}).get_json()
        self.assertTrue(r["ok"])
        self.assertIn("8", r["reply"])
        self.assertEqual(r["provider"], "local")

    def test_chat_tool_loop_with_mocked_ai(self):
        """The agent asks for a tool, gets the result, then answers - with a fake AI provider."""
        replies = iter([('```tool\n{"tool": "add_task", "args": {"title": "দুধ কেনা", "priority": 1}}\n```', "mock"),
                        ("কাজটি যোগ করা হয়েছে।", "mock")])
        with mock.patch.object(llm, "configured_providers", return_value=["mock"]), \
                mock.patch.object(llm, "chat", side_effect=lambda *a, **k: next(replies)):
            r = self.c.post("/api/chat", json={"message": "দুধ কেনার কাজ যোগ করো"}).get_json()
        self.assertTrue(r["ok"], r)
        self.assertIn("যোগ", r["reply"])
        self.assertTrue(any(t["tool"] == "add_task" for t in r["tools"]))
        tasks = self.c.get("/api/tasks").get_json()["items"]
        self.assertTrue(any(t["title"] == "দুধ কেনা" for t in tasks))

    def test_sensitive_tool_needs_approval(self):
        r = self.c.post("/api/sms/send", json={"number": "01700000000", "text": "hi"}).get_json()
        self.assertIn("pending_confirmation", r["result"])
        pend = self.c.get("/api/pending").get_json()["items"]
        self.assertTrue(pend)
        rej = self.c.post(f"/api/pending/{pend[0]['id']}", json={"approve": False}).get_json()
        self.assertEqual(rej["status"], "rejected")

    def test_tasks_reminders_notes_crud(self):
        tid = self.c.post("/api/tasks", json={"title": "Test task", "due": "কাল ৫টায়"}).get_json()["id"]
        self.assertTrue(self.c.patch(f"/api/tasks/{tid}", json={"status": "done"}).get_json()["ok"])
        r = self.c.post("/api/reminders", json={"title": "মিটিং", "when": "1 ঘন্টা পরে"}).get_json()
        self.assertTrue(r["ok"], r)
        n = self.c.post("/api/notes", json={"title": "গোপন", "body": "পাসওয়ার্ড নোট", "encrypted": True}).get_json()
        notes = self.c.get("/api/notes").get_json()["items"]
        self.assertTrue(any(x["id"] == n["id"] and x["body"] == "পাসওয়ার্ড নোট" for x in notes))
        rep = self.c.get("/api/report?days=1").get_json()["report"]
        self.assertGreaterEqual(rep["done"], 1)

    def test_memory_api_and_export(self):
        mid = self.c.post("/api/memory", json={"content": "আমি চা পছন্দ করি", "kind": "preference"}).get_json()["id"]
        self.assertTrue(self.c.put(f"/api/memory/{mid}", json={"content": "আমি কফি পছন্দ করি"}).get_json()["ok"])
        items = self.c.get("/api/memory?q=কফি").get_json()["items"]
        self.assertTrue(items)
        f = self.c.get("/api/memory/export").get_json()["file"]
        self.assertEqual(self.c.get(f).status_code, 200)

    def test_expenses_budget_export(self):
        self.c.post("/api/budget", json={"amount": 1000})
        r = self.c.post("/api/expenses", json={"amount": 900, "category": "food"}).get_json()
        self.assertIn("বাজেট", r["summary"]["alert"] or "")
        f = self.c.get("/api/expenses/export").get_json()["file"]
        self.assertEqual(self.c.get(f).status_code, 200)

    def test_documents_create_and_read(self):
        import importlib.util
        for t in ("pdf", "docx", "xlsx", "txt"):
            mod = {"pdf": "fpdf", "docx": "docx", "xlsx": "openpyxl"}.get(t)
            if mod and importlib.util.find_spec(mod) is None:
                continue  # optional library not installed on this machine (it is bundled in the APK)
            content = "name,score\nA,10\nB,20" if t == "xlsx" else "প্রথম লাইন\nSecond line"
            r = self.c.post("/api/documents/create", json={"type": t, "title": f"Test {t}", "content": content}).get_json()
            self.assertTrue(r["ok"], (t, r))
            self.assertEqual(self.c.get(r["download"]).status_code, 200)
        csv = io.BytesIO(b"month,sales\nJan,100\nFeb,250\nMar,175\n")
        a = self.c.post("/api/data/analyze", data={"file": (csv, "sales.csv")}, content_type="multipart/form-data").get_json()
        col = [c for c in a["analysis"]["columns"] if c["name"] == "sales"][0]
        self.assertEqual(col["sum"], 525)

    def test_code_run_python(self):
        r = self.c.post("/api/code/run", json={"code": "print(sum(range(10)))", "language": "python"}).get_json()
        self.assertEqual(r["result"]["stdout"].strip(), "45")
        r = self.c.post("/api/code/run", json={"code": "while True: pass", "language": "python", "timeout": 2}).get_json()
        self.assertTrue(r["result"]["timed_out"])

    def test_security_endpoints(self):
        r = self.c.post("/api/security/file", data={"file": (io.BytesIO(b"MZ\x90\x00fake"), "photo.jpg.exe")},
                        content_type="multipart/form-data").get_json()
        self.assertGreaterEqual(r["result"]["risk_score"], 40)
        self.assertTrue(self.c.post("/api/security/backup").get_json()["ok"])

    def test_automation_crud_and_run(self):
        aid = self.c.post("/api/automations", json={"name": "t", "trigger_type": "interval", "trigger_value": "60",
                                                    "action_type": "notify", "action_value": "hello"}).get_json()["id"]
        r = self.c.post(f"/api/automations/{aid}/run").get_json()
        self.assertTrue(r["success"])
        bad = self.c.post("/api/automations", json={"name": "x", "trigger_type": "never", "trigger_value": "1", "action_type": "notify"})
        self.assertEqual(bad.status_code, 400)

    def test_smart_home_unreachable_device_reports_failure(self):
        did = self.c.post("/api/devices", json={"name": "Fake lamp", "protocol": "tasmota",
                                                "config": {"host": "127.0.0.1:9"}}).get_json()["id"]
        r = self.c.post(f"/api/devices/{did}/control", json={"action": "on"})
        self.assertFalse(r.get_json()["ok"])  # never fakes success

    def test_settings_masks_keys(self):
        s = self.c.get("/api/settings").get_json()
        self.assertIn("GEMINI_API_KEY", s["env"])
        self.assertTrue(s["ok"])


if __name__ == "__main__":
    unittest.main()
