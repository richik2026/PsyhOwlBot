import os
import unittest
from unittest.mock import patch
from app.miniapp.voice_profile import (
    DEFAULT_MODEL, DEFAULT_STYLE, VOICES, STYLE_PROMPTS, realtime_model,
    session_settings, provider_category, OWNER_ERRORS, RUSSIAN_LANGUAGE, RUSSIAN_ACCENT,
)

class VoiceProfileTests(unittest.TestCase):
    def test_explicit_model_wins_and_empty_uses_default(self):
        for value, expected in (("", DEFAULT_MODEL), ("gpt-realtime-2.1", "gpt-realtime-2.1")):
            with patch.dict(os.environ, {"OPENAI_REALTIME_MODEL": value}):
                self.assertEqual(realtime_model(), expected)

    def test_every_saved_voice_and_style(self):
        for voice in VOICES:
            for style in STYLE_PROMPTS:
                data = session_settings("Safety instructions", {"voice":voice,"style":style})
                self.assertEqual(data["audio"]["output"]["voice"], voice)
                self.assertEqual(data["audio"]["input"]["format"]["rate"], 24000)
                self.assertEqual(data["audio"]["output"]["format"]["rate"], 24000)
                self.assertIn("Safety instructions", data["instructions"])
                self.assertIn(STYLE_PROMPTS[style], data["instructions"])
                self.assertIn(RUSSIAN_LANGUAGE, data["instructions"])
                self.assertIn(RUSSIAN_ACCENT, data["instructions"])
                self.assertEqual(data["audio"]["input"]["turn_detection"], {
                    "type":"server_vad","threshold":0.62,"prefix_padding_ms":300,"silence_duration_ms":850,
                    "create_response":True,"interrupt_response":True,
                })
        self.assertEqual(session_settings("", {"voice":"unknown","style":"unknown"})["audio"]["output"]["voice"], DEFAULT_STYLE["voice"])

    def test_native_russian_profile_on_both_current_models(self):
        for model in ("gpt-realtime-2.1", "gpt-realtime-2.1-mini"):
            for voice in VOICES:
                session = session_settings("Original safety instructions", {"voice":voice,"style":"Живой"}, model=model)
                self.assertIn("Original safety instructions", session["instructions"])
                self.assertIn("Native Russian pronunciation (ru-RU)", session["instructions"])
                self.assertIn("не меняют язык ответа", session["instructions"])
                self.assertEqual(session["audio"]["output"]["voice"], voice)

    def test_reasoning_only_for_supported_models(self):
        for model in ("gpt-realtime-2.1", "gpt-realtime-2.1-mini"):
            self.assertEqual(session_settings("", DEFAULT_STYLE, model=model)["reasoning"], {"effort":"low"})
        self.assertNotIn("reasoning", session_settings("", DEFAULT_STYLE, model="gpt-realtime"))
        self.assertEqual(session_settings("", DEFAULT_STYLE)["audio"]["input"]["noise_reduction"], {"type":"near_field"})

    def test_provider_errors_never_expose_raw_details(self):
        for error,status,want in [
            ({"code":"insufficient_quota","message":"secret"}, None,"quota"),
            (None,401,"authentication"), (None,403,"model_access"),
            (None,404,"model_access"),(None,429,"rate_limit"),
            ({"code":["malformed"],"message":"secret"},None,"provider"),
        ]:
            category=provider_category(error,status)
            self.assertEqual(category,want)
            self.assertNotIn("secret", OWNER_ERRORS[category])
