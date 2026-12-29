"""Public source-only measurements reuse the byte positions supplied by the caller."""
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector
from jstring.cli import main
from jstring.review import review
from jstring.review_context import context_json


def span(source, term):
    at = source.encode().index(term.encode())
    return at, at + len(term.encode())


class MeasurementTests(TestCase):
    def test_requested_measure_is_scoped_to_one_query(self):
        path = "Card.js"
        text = 'let size = "🧭".length;'
        args = (path, *span(text, '"🧭".length'))
        inspector = Inspector({path: text})
        before = inspector.at(*args, facts="text_units")
        self.assertIsNone(before["facts"]["text_units"]["comparison"])
        info = inspector.measure_text(*args, required_unit="utf8-bytes")["facts"]["text_units"]
        self.assertEqual(info["comparison"], dict(count=4, unit="utf8-bytes", status="different-count",
                                                  sameCount=False, sameUnit=False))
        info["counts"].clear()
        self.assertEqual(inspector.at(*args, facts="text_units"), before)
        self.assertFalse(inspector.measure_text(*args, required_unit="em")["facts"]["text_units"]["complete"])
        self.assertFalse(inspector.measure_text(path, 0, 1, required_unit="utf8-bytes")["facts"]["text_units"]["complete"])

    def test_explicit_requirement_cli(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "Cell.py"
            path.write_text('len("字")', encoding="utf-8")
            output = StringIO()
            args = ["inspect", str(path), "--start", "0", "--end", "10", "--text-unit", "utf8-bytes"]
            with redirect_stdout(output):
                self.assertEqual(main(args + ["--facts", "text_units"]), 0)
            result = json.loads(output.getvalue())["facts"]["text_units"]
            self.assertEqual((result["unit"], result["count"], result["comparison"]["count"]),
                             ("unicode-scalars", 1, 3))
            self.assertNotIn(folder, output.getvalue())
            with self.assertRaises(SystemExit), redirect_stderr(StringIO()):
                main(args)

    def test_public_operator_selection_including_compound(self):
        path = "Card.go"
        code = "package cells\nfunc grow(p uint8) uint8 { p += 1; p <<= 6; return p >> 5 }"
        view = Inspector({path: code})
        spans = [span(code, term) for term in ("p += 1", "p <<= 6", "p >> 5")]
        outputs = view.screen_operators(path, spans, fact="shift_operands")
        self.assertEqual([r["applicability"]["status"] for r in outputs],
                         ["other-operator", "applicable", "applicable"])
        self.assertEqual(outputs[0]["facts"], {})
        for output in outputs[1:]:
            self.assertTrue(output["facts"]["shift_operands"]["complete"], output)
        self.assertEqual(outputs[1]["facts"]["shift_operands"]["operator"], "<<=")
        self.assertEqual(view.at(path, *spans[2], facts="shifts")["facts"]["shifts"],
                         outputs[2]["facts"]["shift_operands"])

    def test_standard_library_names_and_opaque_imports(self):
        for header, expected in (('"math/rand/v2"', True), ('"io/fs"', True), ('"vendor.example/foo"', False),
                                 ('. "strings"', False), ('"ma\\x74h"', False), ('int8 "fmt"', False)):
            with self.subTest(header=header):
                file = "W.go"
                src = "package cells\nimport " + header + "\nfunc f(x int8) int8 { x >>= 3; return x }"
                result = Inspector({file: src}).at(file, *span(src, "x >>= 3"), facts="shift_operands")
                self.assertEqual(result["facts"]["shift_operands"]["complete"], expected)

    def test_old_queries_do_not_start_new_analysis(self):
        with patch("jstring.go_integers.describe", side_effect=AssertionError()):
            text = "package cells\nfunc f(p int8) int8 { return p >> 3 }"
            view = Inspector({"a.go": text})
            args = ("a.go", *span(text, "p >> 3"))
            self.assertNotIn("shift_operands", view.at(*args, facts="all")["facts"])
            self.assertTrue(view.at(*args, facts="shift_operands")["facts"]["shift_operands"]["complete"])

    def test_default_review_hides_text_counts(self):
        source = '"界面".length'
        end = len(source.encode())
        capture = dict(text=source, range=dict(byteOffset=dict(start=0, end=end)))
        row = dict(file="Cell.js", ruleId="layout", metaVariables=dict(single=dict(SIZE=capture)), **capture)
        report = review(None, {"Cell.js": source.encode()}, [row], captures="SIZE", facts="text_units")
        info = report["items"][0]["after"]["facts"]["text_units"]
        self.assertEqual(info["unit"], "utf16-units")
        self.assertNotIn("counts", info)
        self.assertNotIn("count", info)
        packet = context_json(report).decode()
        self.assertNotIn("界面", packet)
        self.assertIn("utf16-units", packet)
