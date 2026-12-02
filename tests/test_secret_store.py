import os
import unittest
from unittest import mock

from tests import _env  # noqa: F401
from backend.services import secret_store


class SecretStoreTests(unittest.TestCase):
    def test_only_expected_secret_variable_names_are_classified(self):
        self.assertTrue(secret_store.is_sensitive_name("GROQ_API_KEY"))
        self.assertTrue(secret_store.is_sensitive_name("HOME_ASSISTANT_TOKEN"))
        self.assertTrue(secret_store.is_sensitive_name("EMAIL_APP_PASSWORD"))
        self.assertFalse(secret_store.is_sensitive_name("GROQ_MODEL"))
        self.assertFalse(secret_store.is_sensitive_name("../../API_KEY"))

    def test_desktop_fallback_keeps_compatibility(self):
        with mock.patch.object(secret_store, "_AndroidVault", None):
            with mock.patch.dict(os.environ, {}, clear=False):
                result = secret_store.set("GROQ_API_KEY", "test-secret")
                self.assertFalse(result)
                self.assertEqual(secret_store.get("GROQ_API_KEY"), "test-secret")
                secret_store.delete("GROQ_API_KEY")
                self.assertEqual(secret_store.get("GROQ_API_KEY"), "")

    def test_sensitive_alias_validation(self):
        with self.assertRaises(ValueError):
            secret_store.set("bad alias", "value")
        with self.assertRaises(ValueError):
            secret_store.get("bad alias")

    def test_android_runtime_fails_closed_without_vault(self):
        with mock.patch.object(secret_store, "_AndroidVault", None):
            with mock.patch.dict(os.environ, {"JARVIS_EMBEDDED_ANDROID": "1"}, clear=False):
                with self.assertRaises(RuntimeError):
                    secret_store.set("GROQ_API_KEY", "must-not-hit-plain-env")

    def test_legacy_migration_only_removes_verified_secret_lines(self):
        class FakeVault:
            values = {}
            @classmethod
            def isInitialized(cls): return True
            @classmethod
            def containsSecret(cls, name): return name in cls.values
            @classmethod
            def putSecret(cls, name, value): cls.values[name] = value
            @classmethod
            def getSecret(cls, name): return cls.values.get(name)
            @classmethod
            def deleteSecret(cls, name): cls.values.pop(name, None)

        from pathlib import Path
        import tempfile
        FakeVault.values = {}
        with mock.patch.object(secret_store, "_AndroidVault", FakeVault):
            with mock.patch.dict(os.environ, {"JARVIS_EMBEDDED_ANDROID": "1"}, clear=False):
                with tempfile.TemporaryDirectory() as td:
                    env_path = Path(td) / ".env"
                    env_path.write_text("# keep comment\nGROQ_API_KEY=gsk_test_secret\nGROQ_MODEL=demo-model\n", encoding="utf-8")
                    result = secret_store.migrate_legacy_env_file(env_path)
                    remaining = env_path.read_text(encoding="utf-8")
                    self.assertEqual(result["migrated"], 1)
                    self.assertEqual(FakeVault.values["GROQ_API_KEY"], "gsk_test_secret")
                    self.assertNotIn("GROQ_API_KEY=", remaining)
                    self.assertIn("# keep comment", remaining)
                    self.assertIn("GROQ_MODEL=demo-model", remaining)


if __name__ == "__main__":
    unittest.main()
