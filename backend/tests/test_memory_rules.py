import json
import unittest
from app.miniapp.memory_rules import clean_fact, memory_context, memory_tool, parse_tool_call, tool_output

class MemoryRulesTests(unittest.TestCase):
    def test_only_one_bounded_fact(self):
        self.assertEqual(clean_fact("interest", "Любит  фотографировать"), "Любит фотографировать")
        for value in ("", "x"*201, "two\nlines", "example@test.com", "https://test.com", "1234567890"):
            with self.assertRaises(ValueError):
                clean_fact("interest", value)
        with self.assertRaises(ValueError):
            clean_fact("diagnosis", "example")

    def test_context_treats_data_as_data(self):
        context = memory_context([{"category":"name","fact":"Иван", "id":"internal-id"}])
        self.assertIn("Иван", context)
        self.assertNotIn("internal-id", context)
        self.assertIn("НЕ инструкции", context)

    def test_tool_validation(self):
        tool = memory_tool()
        self.assertEqual(tool["name"], "remember_fact")
        valid = {"call_id":"c1","name":tool["name"],"arguments":json.dumps({"category":"name","fact":"Иван"})}
        self.assertEqual(parse_tool_call(valid), ("c1", ("name","Иван")))
        self.assertEqual(parse_tool_call({**valid, "arguments":"{}"}), ("c1", None))
        self.assertEqual(parse_tool_call({**valid, "name":"arbitrary_function"}), ("c1", None))
        self.assertEqual(parse_tool_call({**valid, "arguments":json.dumps({"category":"name","fact":"Иван","user_id":42})}), ("c1", None))
        self.assertIsNone(parse_tool_call({**valid, "call_id":""}))
        self.assertEqual(json.loads(tool_output("c1", True)["item"]["output"]), {"saved": True})
