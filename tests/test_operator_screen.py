"""Opt-in routing excludes only an exact, different outer operator."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from jstring import Inspector
from jstring.cli import main
from tests.test_state_review import record


class OperatorScreenTests(unittest.TestCase):
    def test_nested_positions_keep_order_and_duplicates(self):
        text = b"def f():\n    return (2 << 1) + 3"
        view = Inspector({"panel.py": text})
        spans = []
        for expr in [b"(2 << 1) + 3", b"2 << 1", b"2 << 1", b"2", b"2 <<"]:
            start = text.index(expr)
            spans.append((start, start + len(expr)))
        original = view.at_many("panel.py", spans, facts="shifts")
        answer = view.screen_operators("panel.py", spans, fact="shifts")
        self.assertEqual([a["applicability"]["status"] for a in answer],
                         ["other-operator", "applicable", "applicable", "unknown", "unknown"])
        self.assertEqual(answer[0]["facts"], {})
        for old, new in zip(original[1:], answer[1:], strict=True):
            self.assertEqual(old, {k: v for k, v in new.items() if k != "applicability"})
        answer[1]["facts"]["shifts"].clear()
        self.assertTrue(answer[2]["facts"]["shifts"]["complete"])

    def test_syntax_check_does_not_use_types_or_values(self):
        raw = "def f(a, b):\n    return a / b"
        view = Inspector({"p.py": raw})
        span = [(raw.index("a / b"), len(raw))]
        result, = view.screen_operators("p.py", span, fact="shifts")
        self.assertEqual(result["applicability"]["status"], "other-operator")
        self.assertIsNone(view._resolver)
        self.assertIsNone(view._dataflow)
        result, = view.screen_operators("p.py", span, fact="quotients")
        self.assertEqual(result["applicability"]["status"], "applicable")
        self.assertFalse(result["facts"]["quotients"]["complete"])

    def test_parse_errors_comments_and_limits(self):
        raw = "function row(){return 2 /* >> */ + 1;}"
        start, end = raw.index("2"), raw.index(";")
        view = Inspector({"p.js": raw})
        result, = view.screen_operators("p.js", [(start, end)], fact="shifts")
        self.assertEqual(result["applicability"]["operator"], "+")
        invalid = Inspector({"p.js": raw[:-1]})
        result, = invalid.screen_operators("p.js", [(start, end)], fact="shifts")
        self.assertEqual(result["applicability"]["status"], "unknown")
        with self.assertRaisesRegex(ValueError, "requires"):
            view.screen_operators("p.js", [], fact="guards")
        with self.assertRaisesRegex(ValueError, "limit"):
            view.screen_operators("p.js", [(start, end)] * 2049, fact="shifts")

    def test_annotation_accepts_whole_matches_and_rejects_stale_spans(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "Panel.java"
            src = b"class Panel {int f(){return (4<<2) + 2;}}"
            path.write_bytes(src)
            rows = [record(src, token, str(path)) for token in (b"4<<2", b"(4<<2) + 2", b"4<<2")]
            rows[-1]["text"] = "3<<1"
            for row in rows:
                row.pop("metaVariables")
            output = StringIO()
            args = ["annotate", str(path), "--match", "--check-operator", "--facts", "shifts"]
            with patch("sys.stdin", StringIO(json.dumps(rows))), redirect_stdout(output):
                self.assertEqual(main(args), 0)
            a, b, c = [json.loads(line)["analysis"] for line in output.getvalue().splitlines()]
            self.assertTrue(a["facts"]["shifts"]["complete"])
            self.assertNotIn(str(path.parent), json.dumps(a))
            self.assertEqual(b["applicability"]["status"], "other-operator")
            self.assertIn("does not match", c["error"])
            with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                main(args[:-1] + ["shifts,state"])

    def test_caller_edges_in_cli_use_portable_file_keys(self):
        with TemporaryDirectory() as tmp:
            p, q = (Path(tmp) / name for name in ("grid.py", "page.py"))
            text = "def width(n):\n    return n+1"
            p.write_bytes(text.encode())
            q.write_bytes(b"import grid\ndef show():\n    return grid.width(3)\n")
            out = StringIO()
            with redirect_stdout(out):
                self.assertEqual(main(["inspect", str(p), "--start", str(text.index("n+1")),
                                       "--end", str(len(text)), "--with-source", str(q), "--facts", "callers"]), 0)
            data = json.loads(out.getvalue())
            edge, = data["facts"]["callers"]["edges"]
            self.assertFalse(Path(edge["callerFile"]).is_absolute())
            self.assertEqual(edge["calleeFile"], data["file"])
            self.assertTrue(edge["callerFile"].endswith("page.py"))
