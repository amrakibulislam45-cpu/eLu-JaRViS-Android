import unittest

from tests import _env  # noqa: F401
from backend.services import voice


class VoiceStateMachineTests(unittest.TestCase):
    def setUp(self):
        self.machine = voice.VoiceStateMachine()

    def test_normal_voice_flow(self):
        for state in ("LISTENING", "RECORDING", "TRANSCRIBING", "PROCESSING", "GENERATING_RESPONSE", "SPEAKING", "IDLE"):
            result = self.machine.transition(state)
        self.assertEqual(result["state"], "IDLE")
        self.assertEqual(len(result["history"]), 7)

    def test_rejects_invalid_transition(self):
        # A valid start followed by an illegal direct jump is rejected.
        self.machine.transition("LISTENING")
        with self.assertRaises(voice.InvalidVoiceTransition):
            self.machine.transition("GENERATING_RESPONSE")

    def test_unknown_state_rejected(self):
        with self.assertRaises(voice.InvalidVoiceTransition):
            self.machine.transition("MAGIC")


class VoicePolicyTests(unittest.TestCase):
    def test_local_only_requires_verified_on_device_stt(self):
        settings = voice.validate_settings(None, {"mode": "LOCAL_ONLY"})
        no_device = voice.choose_engine("stt", settings, {"android_recognition_available": True}, True)
        self.assertFalse(no_device["available"])
        yes_device = voice.choose_engine("stt", settings, {"android_on_device_available": True}, True)
        self.assertTrue(yes_device["available"])
        self.assertEqual(yes_device["processing"], "local")

    def test_cloud_stt_requires_explicit_consent(self):
        settings = voice.validate_settings(None, {"stt": "cloud"})
        result = voice.choose_engine("stt", settings, {}, True)
        self.assertFalse(result["available"])
        consented = voice.validate_settings(settings, {"allow_cloud_audio": True})
        result = voice.choose_engine("stt", consented, {}, True)
        self.assertTrue(result["available"])
        self.assertEqual(result["processing"], "cloud")

    def test_android_recognizer_locality_is_not_assumed(self):
        settings = voice.validate_settings(None, {"allow_cloud_audio": True})
        result = voice.choose_engine("stt", settings, {"android_recognition_available": True}, True)
        self.assertTrue(result["available"])
        self.assertEqual(result["processing"], "unknown")

    def test_tts_does_not_claim_cloud_adapter(self):
        settings = voice.validate_settings(None, {"mode": "PREMIUM_CLOUD"})
        result = voice.choose_engine("tts", settings, {"native_tts_available": True}, True)
        self.assertFalse(result["available"])

    def test_manual_speed_overrides_automatic(self):
        settings = voice.validate_settings(None, {"speed_mode": "normal", "rate": 1.5})
        self.assertEqual(voice.adaptive_rate("important instructions", settings, "important"), 1.0)
        custom = voice.validate_settings(settings, {"speed_mode": "custom", "rate": 1.4})
        self.assertEqual(voice.adaptive_rate("hi", custom), 1.4)

    def test_settings_validation(self):
        with self.assertRaises(ValueError):
            voice.validate_settings(None, {"mode": "UNLIMITED"})
        with self.assertRaises(ValueError):
            voice.validate_settings(None, {"rate": 4})

    def test_data_saver_blocks_cloud_stt_and_prefers_native_tts(self):
        settings = voice.validate_settings(None, {"mode": "DATA_SAVER", "stt": "cloud", "tts": "browser", "allow_cloud_audio": True})
        stt = voice.choose_engine("stt", settings, {}, True)
        tts = voice.choose_engine("tts", settings, {"native_tts_available": True, "browser_tts_available": True}, True)
        self.assertFalse(stt["available"])
        self.assertEqual(tts["engine"], "android_native_tts")

    def test_low_power_blocks_cloud_stt_even_with_consent(self):
        settings = voice.validate_settings(None, {"mode": "LOW_POWER", "stt": "cloud", "allow_cloud_audio": True})
        result = voice.choose_engine("stt", settings, {}, True)
        self.assertFalse(result["available"])


if __name__ == "__main__":
    unittest.main()
