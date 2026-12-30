"""Whole matches and named AST captures use one immutable input snapshot."""
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from jstring.cli import main

FILE = "draw.py"
SOURCE = "# 蓝 🎨\ndef page(n):\n    tone=n+1\n    return tone\n".encode()
FIRST = SOURCE.index(b"return")


def span(start, text):
    return dict(text=text, range={"byteOffset": {"start": start, "end": start+len(text.encode())}})


def row():
    return dict(span(FIRST, "return tone"), file=FILE, language="Python", ruleId="paint",
                metaVariables={"single": {"X": span(FIRST+7, "tone")}})


def encode(rows):
    return b"\n".join(r if isinstance(r, bytes) else json.dumps(r).encode() for r in rows)


class MatchTests(unittest.TestCase):
    def run_cli(self, items, *options, files=None, text=False):
        data = encode(items)
        files = files or {FILE: SOURCE}
        input_ = io.StringIO(data.decode()) if text else io.BytesIO(data)
        output = io.StringIO() if text else io.BytesIO()
        with (patch.object(sys, "stdin", input_), patch.object(sys, "stdout", output),
              patch.object(Path, "read_bytes", autospec=True,
                           side_effect={Path(k): v for k, v in files.items()}.__getitem__) as reader):
            self.assertEqual(main(["decide", *files, *options]), 0)
            self.assertEqual(reader.call_count, len(files))
        rows = [json.loads(line) for line in output.getvalue().splitlines()]
        self.assertEqual([r["line"] for r in rows], list(range(1, len(items)+1)))
        return [r["decision"] for r in rows]

    def test_whole_and_single_capture_match_explicit_requests(self):
        for capture in ("X", "$X", None):
            options = ["--capture", capture] if capture is not None else []
            picked = row()["metaVariables"]["single"]["X"] if capture else row()
            direct = dict(file=FILE, **picked["range"]["byteOffset"], fact="syntax", text=picked["text"])
            expected = self.run_cli([direct])
            self.assertEqual(expected[0]["reason"], "solved")
            self.assertEqual(self.run_cli([row()], "--ast-grep", "syntax", *options, text=True), expected)

    def test_contract_and_interactive_preserve_order(self):
        raw = dict(row(), fact="symbols", contract={"boundary": "file"})
        for window in ("1", "32", "256"):
            results = self.run_cli([raw, b"bad", row()], "--window", window, "--interactive",
                                   "--ast-grep", "argument_sources", "--capture", "X",
                                   "--contract", '{"boundary":"function"}')
            self.assertEqual([r["reason"] for r in results], ["solved", "invalid_input", "solved"])
            self.assertEqual(results[0], results[2])
            fact = results[0]["answer"]["facts"]["argument_sources"]
            self.assertEqual(fact["comparison"], "parameter-component")

    def test_sql_statement_reads_source_only(self):
        raw = b"SELECT coalesce(NULL, 6);"
        item = dict(span(0, raw[:-1].decode()), file="Page.sql", language="sql")
        result, = self.run_cli([item], "--ast-grep", "sql_logic", "--contract",
                               '{"builtins":"standard","dialect":"sqlite"}', files={"Page.sql": raw})
        self.assertEqual(result["reason"], "solved")
        part = result["answer"]["facts"]["sql_logic"]
        self.assertEqual((part["kind"], part["value"]), ("integer", 6))
        evidence = {e["role"]: e["byteOffset"] for e in part["evidence"]}
        self.assertEqual(evidence["projection"], dict(start=7, end=len(raw)-1))

    def test_selection_and_language_guards(self):
        bad = [dict(row(), file="undeclared.py"), dict(row(), file=""), dict(row(), language="java"),
               dict(row(), language=1), dict(row(), text="return blue"), dict(row(), range={}),
               dict(row(), metaVariables=None), dict(row(), metaVariables={"single": []})]
        for item in [span(SOURCE.index(b"tone"), "tone"), span(FIRST+7, "blue"),
                     span(True, "t"), {}, None]:
            bad.append(dict(row(), metaVariables={"single": {"X": item}}))
        extra = row()
        extra["metaVariables"]["single"]["$X"] = span(FIRST+7, "tone")
        bad.append(extra)
        options = ("--ast-grep", "syntax", "--capture", "$X")
        replies = self.run_cli([*bad, row()], *options)
        self.assertEqual([r["reason"] for r in replies], ["invalid_input"]*len(bad)+["solved"])

    def test_bad_inputs_do_not_block_the_next_row(self):
        raw = encode([row()])
        bad = [b"\xff", b"", b'[{}]', b"null", raw[:-1]+b',"file":"draw.py"}',
               raw[:-1]+b',"field":NaN}', raw[:-1]+b',"field":"\\ud800"}', b" "*(128*1024+1)]
        replies = self.run_cli([*bad, raw.ljust(128*1024)], "--ast-grep", "syntax", "--window", "2")
        self.assertEqual([r["reason"] for r in replies], ["invalid_input"]*len(bad)+["solved"])

    def test_input_formats_are_explicit(self):
        direct = dict(file=FILE, start=FIRST, end=FIRST+11, fact="syntax", text="return tone")
        self.assertEqual(self.run_cli([direct], "--ast-grep", "syntax")[0]["reason"], "invalid_input")
        self.assertEqual(self.run_cli([row()])[0]["reason"], "invalid_input")

    def test_invalid_command_rejected_before_reading_sources(self):
        for options in (["--ast-grep", "syntax,value"], ["--ast-grep", "unknown"],
                        ["--capture", "X"], ["--contract", "{}"],
                        ["--ast-grep", "syntax", "--capture", "$"],
                        ["--ast-grep", "syntax", "--capture", "$$X"],
                        ["--ast-grep", "syntax", "--contract", '{"a":0,"a":0}'],
                        ["--ast-grep", "syntax", "--contract", '{"x":"\\ud800"}'],
                        ["--ast-grep", "syntax", "--contract", "{}"+" "*65536]):
            with self.subTest(args=options[:2]), patch.object(sys, "stderr", io.StringIO()), \
                    patch.object(Path, "read_bytes", side_effect=AssertionError), self.assertRaises(SystemExit):
                main(["decide", FILE, *options])

    def test_unexpected_failure_does_not_become_invalid_input(self):
        issue = RuntimeError("planner error")
        with patch("jstring.decide_cli._verified", side_effect=issue), self.assertRaises(RuntimeError) as ctx:
            self.run_cli([row()], "--ast-grep", "syntax")
        self.assertIs(ctx.exception, issue)
