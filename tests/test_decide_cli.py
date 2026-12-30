import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from jstring.cli import main
from jstring.inspection import Inspector

FILE = "paint.py"
SOURCE = "# 🎨\nwidth = 2 + 3\n".encode()
START = SOURCE.index(b"2")
ROW = dict(file=FILE, start=START, end=START + 5, fact="syntax", text="2 + 3")
GOOD = json.dumps(ROW).encode()


class DecideCliTests(unittest.TestCase):
    def invoke(self, data, *options):
        binary = isinstance(data, bytes)
        stream = io.BytesIO if binary else io.StringIO
        out = stream()
        with (patch.object(sys, "stdin", stream(data)), patch.object(sys, "stdout", out),
              patch.object(Path, "read_bytes", autospec=True,
                           side_effect={Path(FILE): SOURCE}.__getitem__) as reader):
            self.assertEqual(main(["decide", FILE, *options]), 0)
            self.assertEqual(reader.call_count, 1)
        rows = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual([row["line"] for row in rows], list(range(1, len(rows) + 1)))
        return [row["decision"]["reason"] for row in rows]

    def test_lines(self):
        self.assertEqual(self.invoke(b""), [])
        limit = 128 * 1024
        data = GOOD.ljust(limit) + b"\r\n" + GOOD.ljust(4 * limit) + b"\n\n\xff\n" + GOOD
        self.assertEqual(self.invoke(data), ["solved"] + ["invalid_input"] * 3 + ["solved"])

    def test_strict(self):
        extras = [b'"contract":null', b'"contract":{"a":1,"a":2}', b'"contract":{"a":1.5}',
                  b'"contract":{"a":NaN}', b'"contract":{"a":"\\ud800"}', b'"extra":1',
                  b'"fact":"syntax"']
        bad = [GOOD[:-1] + b"," + field + b"}" for field in extras]
        bad.extend(json.dumps(dict(ROW, **fields)).encode() for fields in
                   [dict(text=None), dict(text="2"), dict(start=True), dict(file="other.py")])
        self.assertEqual(self.invoke(b"\n".join([*bad, GOOD])),
                         ["invalid_input"] * len(bad) + ["solved"])

    def test_window(self):
        views = []
        original = Inspector.decide_many

        def observe(view, requests):
            views.append(view)
            return original(view, requests)

        with patch.object(Inspector, "decide_many", observe):
            self.assertEqual(self.invoke(GOOD.decode() + "\n\n" + GOOD.decode(),
                                         "--window", "2", "--lang", "python",
                                         "--java-index", "declarations"),
                             ["solved", "invalid_input", "solved"])
        self.assertIsNot(views[0], views[1])
        self.assertIs(views[0].evaluator, views[1].evaluator)

    def test_contract_size_and_path(self):
        from jstring.decide_cli import _request
        path = os.path.abspath(FILE)
        prefix = GOOD[:-1] + b',"contract":'
        body = b'{"target":{"file":"paint.py"}'
        raw = prefix + body.ljust(65535) + b"}}"
        self.assertEqual(_request(raw, {path: SOURCE}).contract["target"]["file"], path)
        self.assertEqual(_request(raw[:-2] + b" }}", {path: SOURCE}).reason, "invalid_input")

    def test_diagnostics_distinguish_stale_missing_and_malformed(self):
        from jstring.decide_cli import _request
        path = os.path.abspath(FILE)
        invalid = [(None, "128 KiB"), (b"\xff", "UTF-8"), (GOOD[:-1] + b',"contract":[]}', "contract")]
        for changes, part in (({"text": "3"}, "differs"), ({"file": "no.py"}, "not provided"),
                              ({"end": 9999}, "byte selection"), ({"fact": []}, "string"),
                              ({"cursor": "x"}, "optional")):
            invalid.append((json.dumps(dict(ROW, **changes)).encode(), part))
        for line, part in invalid:
            with self.subTest(wanted=part):
                result = _request(line, {path: SOURCE})
                self.assertEqual(result.reason, "invalid_input")
                self.assertIsNone(result.answer)
                self.assertIn(part, result.diagnostics[0])

    def test_each_batch_is_bounded_and_ordered(self):
        sizes = []
        original = Inspector.decide_many

        def observe(view, requests):
            sizes.append(len(requests))
            return original(view, requests)

        with patch.object(Inspector, "decide_many", observe):
            data = b"\n".join([GOOD] * 31 + [b"", GOOD, b"{..}"] + [GOOD] * 38)
            result = self.invoke(data, "--window", "35")
            self.assertEqual(result, ["solved"] * 31 + ["invalid_input", "solved", "invalid_input"]
                             + ["solved"] * 38)
        self.assertEqual(sizes, [31, 2, 32, 3, 2])

    def test_broken_backend_size_is_not_a_row_error(self):
        with patch.object(Inspector, "decide_many", return_value=[]):
            with self.assertRaisesRegex(RuntimeError, "decision count"):
                self.invoke(GOOD)

    def test_unexpected(self):
        with patch.object(Inspector, "decide_many", side_effect=ValueError("unexpected")):
            with self.assertRaisesRegex(ValueError, "unexpected"):
                self.invoke(GOOD)

    def test_usage(self):
        for args in ([], [FILE, "--window", "0"], [FILE, "--window", "2049"]):
            with patch.object(sys, "stderr", io.StringIO()), self.assertRaises(SystemExit) as err:
                main(["decide", *args])
            self.assertEqual(err.exception.code, 2)
