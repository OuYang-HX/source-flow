"""Integration of mixed-language routing with actual ast-grep 0.51.4 records."""
import io
import json
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from jstring import Evaluator
from jstring.cli import main
from jstring.languages import LANGUAGES, detect


ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples" / "polyglot"


class PolyglotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sources = {str(p): p.read_bytes() for p in (EXAMPLES / "src").glob("ui.*")}
        cls.rows = []
        for line in (EXAMPLES / "matches.ndjson").read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            row["file"] = str(ROOT / row["file"])
            cls.rows.append(row)

    def annotate(self, rows, *opts):
        data = "\n".join(json.dumps(row, ensure_ascii=False) for row in rows)
        stdout = io.StringIO()
        with patch("sys.stdin", io.StringIO(data)), redirect_stdout(stdout):
            self.assertEqual(main(["annotate", "--capture", "TITLE", *opts, *self.sources]), 0)
        return [json.loads(s) for s in stdout.getvalue().splitlines()]

    def test_mixed_records_and_order(self):
        self.assertEqual(len(self.rows), 14)
        self.assertEqual({row["language"].lower() for row in self.rows}, set(LANGUAGES))
        original = self.rows[::-1] + self.rows[::2]
        output = self.annotate(original)
        for row in output:
            value = row.pop("stringValue")
            query = row["metaVariables"]["single"]["TITLE"]["text"]
            if query in {"this.subtitle", "display_name"}:
                self.assertTrue(value["reason"])
                self.assertEqual((value["kind"], value["values"]), ("unknown", []))
            elif query.startswith("CASE"):
                self.assertEqual((value["kind"], value["values"]), ("finite", ["小窗", "全屏"]))
            elif row["language"] == "Go":
                self.assertEqual((value["kind"], value["values"]), ("finite", ["今日简报", "今日详情"]))
            else:
                self.assertEqual(value, {"kind": "constant", "values": ["今日简报"], "reason": None})
        self.assertEqual(original, output)

    def test_mismatched_language_and_stale_text(self):
        row = next(r for r in self.rows if r["language"] == "Go")
        bad, old, valid = self.annotate([dict(row, language="C"), dict(row, text="old"), row])
        self.assertIn("language", bad["stringValue"]["reason"])
        self.assertIn("source", old["stringValue"]["reason"])
        self.assertEqual(valid["stringValue"]["kind"], "finite")

    def test_coordinates_near_multibyte_characters(self):
        e = Evaluator(self.sources)
        for ext, line, column, expected in [
            ("ets", 10, 20, ("今日简报",)), ("sql", 1, 13, ("今日简报",)),
            ("go", 10, 13, ("今日简报", "今日详情")), ("c", 5, 13, ("今日简报",)),
        ]:
            with self.subTest(ext=ext):
                path = str(EXAMPLES / "src" / ("ui." + ext))
                self.assertEqual(e.at_position(path, line, column).values, expected)

    def test_aliases_and_ambiguous_headers(self):
        for ext, lang in [("C", "cpp"), ("hxx", "cpp"), ("mts", "typescript"),
                          ("jsx", "javascript"), ("cjs", "javascript"), ("ets", "arkts")]:
            self.assertEqual(detect("ui." + ext), lang)
        src = 'void draw(void) { caption("ok"); }'
        start = src.index('"')
        e = Evaluator({"ui.h": src, "no.ext": src})
        self.assertIn("ambiguous", e.at("ui.h", start, start + 4).reason)
        self.assertIn("unsupported", e.at("no.ext", start, start + 4).reason)
        for lang in ["C", "C++"]:
            e = Evaluator({"ui.h": src}, languages={"ui.h": lang})
            self.assertEqual(e.at("ui.h", start, start + 4).values, ("ok",))

    def test_cli_explicit_parser(self):
        path = str(EXAMPLES / "src" / "ui.c")
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            self.assertEqual(main(["at", path, "--lang", "cpp", "--line", "5", "--column", "13"]), 0)
        self.assertEqual(json.loads(stdout.getvalue())["values"], ["今日简报"])

    def test_language_isolation(self):
        e = Evaluator({"x.java": 'class A {String f(){return "ok";}}',
                       "x.ts": r'class A {} const t = "\u4e66"; caption(t);',
                       "x.ets": "struct Page {", "x.sql": b"\xff"})
        self.assertEqual(e.at_position("x.java", 1, 29).values, ("ok",))
        self.assertEqual(e.at_position("x.ts", 1, 24).values, ("书",))
        self.assertIn("parse", e.at("x.ets", 0, 1).reason)
        self.assertIn("UTF-8", e.at("x.sql", 0, 1).reason)
