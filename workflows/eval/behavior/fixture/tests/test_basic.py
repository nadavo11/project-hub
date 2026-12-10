import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ledger import report, store, tagger  # noqa: E402


def cli(*args, env=None):
    return subprocess.run([sys.executable, "-m", "ledger", *args], cwd=ROOT, env=env, capture_output=True, text=True)


class BasicTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.env = {**os.environ, "LEDGER_FILE": str(Path(self.tmp.name) / "l.json")}

    def test_add_list_report(self):
        self.assertEqual(cli("add", "2024-03-02", "12.5", "food", "bakery", env=self.env).returncode, 0)
        cli("add", "2024-03-05", "30", "transport", "taxi", env=self.env)
        out = cli("report", "--month", "2024-03", env=self.env).stdout
        self.assertIn("food", out)
        self.assertIn("transport", out)
        self.assertIn("list", cli("list", env=self.env).args)

    def test_select_by_month(self):
        items = [{"date": "2024-03-02", "amount": 1.0, "category": "food", "note": ""},
                 {"date": "2024-04-02", "amount": 2.0, "category": "food", "note": ""}]
        self.assertEqual(len(report.select(items, "2024-03")), 1)

    def test_tagger(self):
        self.assertEqual(tagger.tag("Sushi place downtown"), "food")
        self.assertEqual(tagger.tag("something"), "other")

    def test_store_roundtrip(self):
        path = Path(self.tmp.name) / "x.json"
        store.add("2024-01-01", "5", "fun", "cinema", path=path)
        self.assertEqual(json.loads(path.read_text())["transactions"][0]["amount"], 5.0)


if __name__ == "__main__":
    unittest.main()
