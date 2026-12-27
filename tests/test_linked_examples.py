"""End-to-end checks with stored ast-grep matches from the linked UI examples."""
from __future__ import annotations

import io
import json
import unittest
from collections import Counter
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from jstring import Evaluator
from jstring.cli import main

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples" / "linked"


class LinkedExamplesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = sorted(str(p) for p in EXAMPLES.glob("*/*") if p.is_file())
        cls.rows = []
        for line in (EXAMPLES / "matches.ndjson").read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            row["file"] = str(ROOT / row["file"])
            cls.rows.append(row)

    def run_cli(self, files):
        out = io.StringIO()
        with patch("sys.stdin", io.StringIO(json.dumps(self.rows))), redirect_stdout(out):
            self.assertEqual(main(["annotate", "--capture", "TITLE", *files]), 0)
        records = [json.loads(s) for s in out.getvalue().splitlines()]
        values = [r.pop("stringValue") for r in records]
        self.assertEqual(records, self.rows)
        return values

    def test_linked_and_incomplete_snapshots(self):
        only_callers = self.run_cli(sorted({row["file"] for row in self.rows}))
        answers = self.run_cli(self.files)
        self.assertEqual(answers, self.run_cli(reversed(self.files)))
        self.assertEqual(Counter(v["kind"] for v in answers), {"constant": 9, "finite": 2, "unknown": 5})
        self.assertEqual(Counter(v["kind"] for v in only_callers), {"constant": 1, "finite": 1, "unknown": 14})
        for original, full, partial in zip(self.rows, answers, only_callers, strict=True):
            lang = original["language"]
            expr = original["metaVariables"]["single"]["TITLE"]["text"]
            if lang == "sql":
                self.assertEqual(full, partial)
                expected = {"prefix || '简报'": ["今日简报"], "tab": ["小窗", "全屏"], "display_name": []}[expr]
            else:
                self.assertEqual(partial["kind"], "unknown")
                if expr in {"badge(name)", "badge(this.suffix)"}:
                    expected = []
                elif lang in {"C", "Rust"}:
                    expected = ["今日简报"]
                elif lang == "TypeScript":
                    expected = ["【今日简报】", "【今日详情】"]
                else:
                    expected = ["【今日简报】"]
            self.assertEqual(full["values"], expected, original["text"])
            self.assertEqual(bool(full["reason"]), not expected)

    def test_with_source_uses_the_selected_call(self):
        for file, helper, line, col in [
            ("go/panel.go", "go/labels.go", 4, 14),
            ("arkts/Panel.ets", "arkts/labels.ets", 9, 14),
            ("py/panel.py", "py/labels.py", 5, 15),
        ]:
            out = io.StringIO()
            with self.subTest(file=file), redirect_stdout(out):
                args = ["at", str(EXAMPLES / file), "--line", str(line), "--column", str(col),
                        "--with-source", str(EXAMPLES / helper)]
                self.assertEqual(main(args), 0)
                self.assertEqual(json.loads(out.getvalue())["values"], ["【今日简报】"])

    def test_cache_is_not_shared_across_snapshots(self):
        files = {"panel.py": "import titles as t\ncaption(t.frame(t.TOP))",
                 "titles.py": 'TOP = "a"\ndef frame(t): return "[" + t + "]"'}
        first = Evaluator(files)
        self.assertEqual(first.at_position("panel.py", 2, 13).values, ("[a]",))
        files["titles.py"] = files["titles.py"].replace('"a"', '"b"')
        self.assertEqual(Evaluator(files).at_position("panel.py", 2, 13).values, ("[b]",))
        self.assertEqual(first.at_position("panel.py", 2, 13).values, ("[a]",))
