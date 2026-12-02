"""First-run account setup: no built-in username/password, every user picks their own."""
import unittest

from tests import _env  # noqa: F401
from backend.app import create_app


class FirstRunSetupTests(unittest.TestCase):
    def test_setup_flow(self):
        app = create_app(start_scheduler=False)
        app.testing = True
        c = app.test_client()
        if not c.get("/api/health").get_json()["setup_needed"]:
            self.skipTest("account already created by another test in this process")

        # fresh install: setup required, nothing can log in, no default 'owner' account
        self.assertTrue(c.get("/api/health").get_json()["setup_needed"])
        self.assertEqual(c.post("/api/auth/login", json={"username": "owner", "password": "1234"}).status_code, 401)

        # validation
        self.assertEqual(c.post("/api/auth/setup", json={"password": "abcd"}).status_code, 400)             # no username
        self.assertEqual(c.post("/api/auth/setup", json={"username": "ab", "password": "abcd"}).status_code, 400)
        self.assertEqual(c.post("/api/auth/setup", json={"username": "rakib", "password": "12"}).status_code, 400)
        self.assertTrue(c.get("/api/health").get_json()["setup_needed"])

        # user-chosen credentials
        r = c.post("/api/auth/setup", json={"username": "rakib", "password": "s3cret!", "name": "Rakib"})
        self.assertTrue(r.get_json()["ok"])
        self.assertEqual(r.get_json()["username"], "rakib")
        h = c.get("/api/health").get_json()
        self.assertFalse(h["setup_needed"])
        self.assertTrue(h["logged_in"])

        # setup cannot be run a second time (no account takeover)
        self.assertEqual(app.test_client().post("/api/auth/setup", json={"username": "evil", "password": "hack1234"}).status_code, 400)

        # login only works with the chosen credentials
        anon = app.test_client()
        self.assertEqual(anon.post("/api/auth/login", json={"username": "owner", "password": "s3cret!"}).status_code, 401)
        self.assertEqual(anon.post("/api/auth/login", json={"username": "rakib", "password": "wrong"}).status_code, 401)
        self.assertTrue(anon.post("/api/auth/login", json={"username": "rakib", "password": "s3cret!"}).get_json()["ok"])


if __name__ == "__main__":
    unittest.main()
