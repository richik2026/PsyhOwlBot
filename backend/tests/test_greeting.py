from unittest import TestCase
from unittest.mock import patch, MagicMock, AsyncMock
import asyncio
import os
from app.miniapp.ai import greeting, INSTRUCTIONS, ask_ai


class ConversationTests(TestCase):
    def test_only_hello(self):
        self.assertEqual(greeting("привет"),"Привет!")
        self.assertEqual(greeting("Криш, привет 👋","Аня"),"Привет, Аня!")
        self.assertEqual(greeting("Добрый вечер, Совёнок!"),"Добрый вечер!")
        self.assertEqual(greeting("Здравствуйте!","Анна"),"Здравствуйте, Анна!")
        self.assertIn("ответь одним приветствием и остановись", INSTRUCTIONS)
        for text in ("Привет, как дела?", "Привет, мне страшно", "Привет! Я в опасности", "Но..."):
            self.assertIsNone(greeting(text))

    def test_yandex_transport(self):
        client=MagicMock()
        response=client.post.return_value.__aenter__.return_value
        response.status=200
        response.json=AsyncMock(return_value={"choices":[{"message":{"content":"Ого!"}}]})
        with patch.dict(os.environ, {"YANDEX_CLOUD_API_KEY":"test","YANDEX_CLOUD_FOLDER_ID":"folder",
                                    "YANDEX_TEXT_MODEL":"yandexgpt/latest"}), patch(
            "app.miniapp.ai.aiohttp.ClientSession", return_value=MagicMock(__aenter__=AsyncMock(return_value=client))):
            self.assertEqual(asyncio.run(ask_ai("Повышение!",provider="yandex")), "Ого!")
        sent=client.post.call_args
        self.assertEqual(sent.kwargs["headers"]["x-data-logging-enabled"],"false")
        self.assertEqual(sent.kwargs["json"]["model"],"gpt://folder/yandexgpt/latest")
        self.assertEqual(sent.kwargs["json"]["messages"][0]["content"], INSTRUCTIONS)
