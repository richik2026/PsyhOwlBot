import os
import unittest
from unittest.mock import patch
from app.miniapp.voice_provider import connection, voice_available, selected_provider, owner_error
from app.miniapp.voice_profile import DEFAULT_STYLE, OWNER_ERRORS

class VoiceProviderTests(unittest.TestCase):
    def config(self, owner):
        return connection(owner=owner, uid=123, instructions="base", style=DEFAULT_STYLE)

    def test_default_and_explicit_openai(self):
        for env in ({}, {"VOICE_OWNER_PROVIDER": "openai"}):
            with patch.dict(os.environ, {"OPENAI_API_KEY":"test", **env}, clear=True):
                c = self.config(False)
                self.assertEqual(c.provider, "openai")
                self.assertEqual(c.headers["Authorization"], "Bearer test")
                self.assertIn("base", c.session["instructions"])
                if not env:
                    self.assertEqual(self.config(True).provider, "openai")

    def test_saved_agent_for_everyone(self):
        with patch.dict(os.environ, {"VOICE_OWNER_PROVIDER":"yandex",
                "YANDEX_CLOUD_API_KEY":"test", "YANDEX_CLOUD_FOLDER_ID":"folder",
                "YANDEX_VOICE_AGENT_ID":"agent"}, clear=True):
            self.assertTrue(voice_available(owner=True))
            self.assertTrue(voice_available(owner=False))
            c = self.config(False)
            self.assertEqual(self.config(True), c)
            self.assertEqual(c.model, "gpt://folder/speech-realtime-deepseek-v4-flash")
            self.assertEqual(c.session["prompt"], {"id":"agent","variables":{}})
            self.assertEqual(c.headers["Authorization"], "Api-Key test")
            self.assertEqual(c.headers["x-data-logging-enabled"], "false")
            self.assertNotIn("instructions", c.session)
            self.assertEqual(c.session["type"], "realtime")
            for direction in ("input", "output"):
                self.assertEqual(c.session["audio"][direction]["format"], {"type":"audio/pcm","rate":44100})
            self.assertEqual(c.session["audio"]["input"]["languages"], ["ru-RU"])
            self.assertNotIn("turn_detection", c.session["audio"]["input"])
            self.assertNotIn("voice", c.session["audio"]["output"])

    def test_missing_agent_fails_closed(self):
        with patch.dict(os.environ, {"VOICE_OWNER_PROVIDER":"yandex", "OPENAI_API_KEY":"test"}, clear=True):
            self.assertEqual(selected_provider(owner=True), "yandex")
            self.assertFalse(voice_available(owner=True))
            with self.assertRaises(ValueError):
                self.config(True)

    def test_owner_errors_identify_provider(self):
        self.assertIn("Yandex", owner_error("yandex", "authentication", OWNER_ERRORS))
        self.assertIn("OpenAI", owner_error("openai", "authentication", OWNER_ERRORS))

    def test_qwen_explicit_selection_leaves_yandex_default(self):
        env = {"VOICE_OWNER_PROVIDER":"yandex", "DASHSCOPE_API_KEY":"synthetic-key",
               "QWEN_REALTIME_URL":"wss://ws-example.ap-southeast-1.maas.aliyuncs.com/api-ws/v1/realtime",
               "QWEN_REALTIME_VOICE":"Tina"}
        with patch.dict(os.environ, env, clear=True):
            self.assertEqual(selected_provider(owner=False), "yandex")
            self.assertEqual(selected_provider(configured="qwen"), "qwen")
            self.assertTrue(voice_available(provider="qwen"))
            c = connection(owner=False, uid=123, instructions="base", style=DEFAULT_STYLE, provider="qwen")
            self.assertEqual(c.model, "qwen3.8-omni-flash-realtime")
            self.assertEqual(c.headers["Authorization"], "Bearer synthetic-key")
            self.assertEqual(c.session["audio"]["input"]["format"]["sample_rate"], 16000)
            self.assertEqual(c.session["audio"]["output"]["format"]["sample_rate"], 24000)
            self.assertEqual(c.session["audio"]["output"]["voice"], "Tina")
            self.assertIn("base", c.session["instructions"])
            self.assertNotIn("prompt", c.session)
            self.assertFalse(c.session["enable_search"])

    def test_qwen_missing_or_unsafe_endpoint_fails_closed(self):
        for url in ("", "wss://example.test/api-ws/v1/realtime",
                    "wss://ws-example.ap-southeast-1.maas.aliyuncs.com/api-ws/v1/realtime?model=x"):
            with patch.dict(os.environ, {"DASHSCOPE_API_KEY":"test","QWEN_REALTIME_URL":url}, clear=True):
                self.assertFalse(voice_available(provider="qwen"))
                with self.assertRaises(ValueError):
                    connection(owner=False, uid=123, instructions="base", style=DEFAULT_STYLE, provider="qwen")
