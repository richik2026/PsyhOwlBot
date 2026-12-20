import json
import unittest
from app.miniapp import topics
from app.miniapp.memory_rules import tool_output


class TopicTests(unittest.TestCase):
    def test_validate(self):
        args = {"topic": "Экзамен", "summary": "Выбрал предмет", "next_step": ""}
        def parse(**updates):
            return topics.parse({"name": topics.SAVE, "arguments": json.dumps({**args, **updates})})
        self.assertEqual(parse()[1]["topic"], "экзамен")
        for patch in ({"user_id": 1}, {"summary": "Пользователь: привет"}, {"topic": ""},
                      {"summary": "a"*401}, {"summary": "8 999 111 22 33"}, {"next_step": None}):
            self.assertIsNone(parse(**patch))
        self.assertEqual(len(list(topics.tools())), 2)

    def test_recent_and_search(self):
        rows = [{"topic": "работа", "summary": str(i), "next_step": ""} for i in range(15)]
        rows.append({"topic":"экзамен", "summary":"Выбрал предмет", "next_step":"Выбрать дату"})
        self.assertNotIn("Выбрать дату", topics.recent_context(rows))
        self.assertEqual(topics.search(rows, "про экзамены"), [rows[-1]])
        self.assertEqual(topics.search(rows, "работа"), rows[:3])
        self.assertEqual(topics.search(rows, "футбол"), [])
        self.assertEqual(json.loads(tool_output("a", {"matches": rows})["item"]["output"])["matches"], rows)
