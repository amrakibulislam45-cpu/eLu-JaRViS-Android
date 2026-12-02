import time
import unittest
from datetime import datetime
from pathlib import Path

from tests import _env  # noqa: F401  (must be first)
from backend import config
from backend.services import agent, assistant, calc, files, memory, security, scheduler


class CalcTests(unittest.TestCase):
    def test_basic_and_bangla_digits(self):
        self.assertEqual(calc.calculate("2+2*3"), 8)
        self.assertEqual(calc.calculate("২+২*৩"), 8)
        self.assertAlmostEqual(calc.calculate("sqrt(144)"), 12)

    def test_unsafe_expression_rejected(self):
        with self.assertRaises(calc.CalcError):
            calc.calculate("__import__('os').system('ls')")

    def test_divide_by_zero(self):
        with self.assertRaises(calc.CalcError):
            calc.calculate("5/0")

    def test_units(self):
        self.assertAlmostEqual(calc.convert_unit(1, "km", "m")["result"], 1000)
        self.assertAlmostEqual(calc.convert_unit(100, "c", "f")["result"], 212)
        self.assertGreater(calc.convert_unit(1, "bigha", "katha")["result"], 0)

    def test_emi(self):
        r = calc.emi(100000, 12, 12)
        self.assertAlmostEqual(r["emi"], 8884.88, places=1)


class TimeParseTests(unittest.TestCase):
    def test_relative_minutes(self):
        now = datetime(2026, 1, 1, 10, 0)
        dt = assistant.parse_when("30 মিনিট পরে", now)
        self.assertEqual((dt - now).total_seconds(), 1800)

    def test_tomorrow_bangla(self):
        now = datetime(2026, 1, 1, 10, 0)
        dt = assistant.parse_when("কাল সকাল ৮টায়", now)
        self.assertEqual((dt.day, dt.hour), (2, 8))

    def test_english(self):
        now = datetime(2026, 1, 1, 10, 0)
        dt = assistant.parse_when("tomorrow at 5 pm", now)
        self.assertEqual((dt.day, dt.hour), (2, 17))


class SecurityTests(unittest.TestCase):
    def test_password(self):
        pw = security.generate_password(20)
        self.assertEqual(len(pw), 20)
        self.assertGreater(security.password_strength(pw)["score"], security.password_strength("1234")["score"])

    def test_phishing_link(self):
        bad = security.check_link("http://paypal-login.verify-account.xyz/secure@login")
        good = security.check_link("https://www.google.com")
        self.assertGreater(bad["risk_score"], good["risk_score"])

    def test_encrypt_roundtrip(self):
        self.assertEqual(security.decrypt(security.encrypt("গোপন নোট")), "গোপন নোট")


class MemoryTests(unittest.TestCase):
    def test_remember_and_relevant(self):
        self.assertEqual(memory.extract_remember("মনে রাখো আমার প্রিয় রং নীল"), "আমার প্রিয় রং নীল")
        memory.add("আমার প্রিয় রং নীল")
        self.assertTrue(any("নীল" in m["content"] for m in memory.relevant("প্রিয় রং কী")))

    def test_quick_intent_memory_and_calc(self):
        reply, trace = agent.quick_intent("মনে রাখো আমার বাসা মিরপুরে")
        self.assertIn("মিরপুর", reply)
        reply, _ = agent.quick_intent("১৫০০ * ২")
        self.assertIn("3000", reply)


class FileSandboxTests(unittest.TestCase):
    def test_escape_blocked(self):
        with self.assertRaises(files.FileError):
            files.resolve("../../etc/passwd")

    def test_write_list_delete(self):
        files.write_file("test/hello.txt", "hi")
        names = [i["name"] for i in files.list_dir("test")["items"]]
        self.assertIn("hello.txt", names)
        files.delete("test/hello.txt")
        self.assertNotIn("hello.txt", [i["name"] for i in files.list_dir("test")["items"]])


class AgentParseTests(unittest.TestCase):
    def test_parse_tool_call(self):
        call = agent.parse_tool_call('ok\n```tool\n{"tool": "web_search", "args": {"query": "news"}}\n```')
        self.assertEqual(call["tool"], "web_search")
        self.assertEqual(call["args"]["query"], "news")
        self.assertIsNone(agent.parse_tool_call("just a normal answer"))


class SchedulerTests(unittest.TestCase):
    def test_reminder_fires_and_repeats(self):
        rid = assistant.add_reminder("ওষুধ খাওয়া", time.time() - 1, repeat="daily")
        scheduler.fire_reminders()
        from backend import database as db
        n = db.query_one("SELECT * FROM notifications WHERE title LIKE ?", ("%ওষুধ খাওয়া%",))
        self.assertIsNotNone(n)
        r = db.query_one("SELECT * FROM reminders WHERE id=?", (rid,))
        self.assertGreater(r["remind_at"], time.time())  # moved to next day
        self.assertEqual(r["active"], 1)

    def test_one_time_reminder_deactivates(self):
        rid = assistant.add_reminder("একবার", time.time() - 1)
        scheduler.fire_reminders()
        from backend import database as db
        self.assertEqual(db.query_one("SELECT active FROM reminders WHERE id=?", (rid,))["active"], 0)


if __name__ == "__main__":
    unittest.main()
