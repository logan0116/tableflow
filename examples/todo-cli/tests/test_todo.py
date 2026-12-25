import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TODO = ROOT / "todo.py"


class TodoCliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.env = {**os.environ, "TODO_FILE": str(Path(self.tmp.name) / "todos.json")}

    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, str(TODO), *args],
            env=self.env,
            text=True,
            capture_output=True,
        )

    def test_add_and_list_plain_text(self):
        self.assertEqual(self.run_cli("add", "buy milk").returncode, 0)
        self.assertEqual(self.run_cli("add", "write demo").returncode, 0)
        result = self.run_cli("list")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.splitlines(), ["[ ] 1 buy milk", "[ ] 2 write demo"])

    def test_done_marks_task(self):
        self.run_cli("add", "buy milk")
        result = self.run_cli("done", "1")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(self.run_cli("list").stdout.splitlines(), ["[x] 1 buy milk"])

    def test_empty_list_plain_text(self):
        self.assertEqual(self.run_cli("list").stdout.strip(), "(empty)")

    def test_unknown_command_exits_2(self):
        result = self.run_cli("bogus")
        self.assertEqual(result.returncode, 2)
        self.assertIn("usage:", result.stderr)

    def test_list_json_fields_and_order(self):
        self.run_cli("add", "buy milk")
        self.run_cli("add", "write demo")
        result = self.run_cli("list", "--json")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(
            json.loads(result.stdout),
            [
                {"id": 1, "text": "buy milk", "done": False},
                {"id": 2, "text": "write demo", "done": False},
            ],
        )

    def test_list_json_unicode_roundtrip(self):
        text = '买牛奶 "加急"\n第二行'
        self.assertEqual(self.run_cli("add", text).returncode, 0)
        result = self.run_cli("list", "--json")
        self.assertEqual(result.returncode, 0)
        self.assertNotIn("\\u", result.stdout)
        self.assertEqual(json.loads(result.stdout)[0]["text"], text)

    def test_list_json_empty_and_missing(self):
        result = self.run_cli("list", "--json")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout), [])
        # 文件存在但为空列表
        store = Path(self.env["TODO_FILE"])
        store.write_text("[]\n", encoding="utf-8")
        result = self.run_cli("list", "--json")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout), [])

    def test_list_json_rejects_extra_args(self):
        self.run_cli("add", "buy milk")
        for args in (("list", "--json", "extra"), ("list", "--xml")):
            result = self.run_cli(*args)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, "")
            self.assertTrue(result.stderr.strip())


if __name__ == "__main__":
    unittest.main()
