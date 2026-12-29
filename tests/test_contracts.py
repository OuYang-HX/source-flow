"""Behavior of exact, same-snapshot, explicit project requirements."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from jstring import Inspector
from jstring.cli import main
from jstring.contracts import parse


def selected(file, text):
    before, part, after = text.split("§")
    return Inspector({file: before + part + after}), (file, len(before.encode()), len((before + part).encode()))


def assess(view, span, key, **contract):
    return view.assess(*span, fact=key, contract=contract)["facts"][key]


_DEC = "@Deprecated static int pick(){return 5;}"
_SOURCE = "class X { " + _DEC + " int wrap(){return §pick()§;}}"
_REF = dict(file="X.java", start=10, end=10 + len(_DEC))


class ExplicitRequirements(unittest.TestCase):
    def test_paths_and_method_conversion_caps(self):
        view, q = selected("m.py", "# 颜色\n§def choose(on):\n    if on:\n        return 2\n    return 0§")
        base = view.at(*q, facts="path_counts")
        self.assertEqual(base["facts"]["path_counts"]["count"], "2")
        for limit, expected in ((1, "over-limit"), (2, "within-limit"), ("9" * 78, "within-limit")):
            answer = view.assess(*q, fact="path_counts", contract={"maximum": limit})
            self.assertEqual(answer["facts"]["path_counts"].pop("comparison"), expected)
            self.assertEqual(answer, base)
        self.assertEqual(view.at(*q, facts="path_counts"), base)
        view, q = selected("X.java", "class X { §Integer pick(int x){ return x; }§ }")
        self.assertEqual(assess(view, q, "boxing", performanceCritical=True, maximum=0)["comparison"],
                         "over-limit")
        with self.assertRaises(ValueError):
            assess(view, q, "boxing", performanceCritical=False, maximum=0)

    def test_invocation_uncertainty_preserved(self):
        view, q = selected("d.py", "def paint(dot, wide):\n    if wide:\n        §dot(1)§\n")
        item = assess(view, q, "invocations", maximum=0)
        self.assertEqual((item["comparison"], item["minCount"], item["maxCount"]), ("crosses-limit", "0", "1"))
        item["evidence"].clear()
        self.assertTrue(assess(view, q, "invocations", maximum=1)["evidence"])
        self.assertNotIn("comparison", view.at(*q, facts="invocations")["facts"]["invocations"])
        view, q = selected("d.py", "def paint(dot):\n    §dot(1)§\n")
        self.assertEqual(assess(view, q, "invocations", maximum="0")["comparison"], "over-limit")

    def test_format_and_schema(self):
        v, q = selected("d.py", '§int("10")§')
        item = assess(v, q, "number_formats", expected=8)
        self.assertEqual(item["comparison"], "different-value")
        self.assertNotIn("comparison", v.at(*q, facts="number_formats")["facts"]["number_formats"])
        for value in (False, 1, 37, "8", [], None):
            with self.assertRaises(ValueError):
                assess(v, q, "number_formats", expected=value)
        v, q = selected("d.sql", "CREATE TABLE §marks§ (score INT); CREATE INDEX rank_a ON marks (score);")
        item = assess(v, q, "sql_indexes", rows=80, largeAt=20, maxExplicit=0)
        self.assertEqual(item["comparison"], "over-limit")
        self.assertNotIn("comparison", v.at(*q, facts="sql_indexes")["facts"]["sql_indexes"])
        v, q = selected("Mark.java", "final class §Mark§ {}")
        self.assertEqual(assess(v, q, "comparison_methods", persistent=True)["status"], "missing-declaration")
        self.assertFalse(v.at(*q, facts="comparison_methods")["facts"]["comparison_methods"]["complete"])

    def test_exact_declaration_required_and_no_persistence(self):
        v, q = selected("X.java", _SOURCE)
        key = "api_contracts"
        original = v.at(*q, facts=key)
        self.assertEqual(original["facts"][key]["verdict"], "marked")
        for refs, complete in (([_REF], False), ([_REF] * 2, True), ([dict(_REF, start=11)], True),
                               ([dict(_REF, file="extra.java")], True)):
            self.assertFalse(assess(v, q, key, blocked=refs, complete=complete)["complete"])
        for refs, result in (([_REF], "prohibited"), ([], "not-prohibited")):
            self.assertEqual(assess(v, q, key, blocked=refs, complete=True)["verdict"], result)
        rows = [dict(_REF, version=i, present=i == 1) for i in (1, 2)]
        a = assess(v, q, key, targets=[2], rows=rows, complete=True)
        self.assertEqual((a["verdict"], a["missingVersions"]), ("unavailable", [2]))
        self.assertFalse(assess(v, q, key, targets=[3], rows=rows, complete=True)["complete"])
        self.assertEqual(v.at(*q, facts=key), original)

    def test_rejected_shapes_and_bad_spans(self):
        v, q = selected("d.py", "§def x():\n    return 1§")
        for value in (False, None, {}, [1], 3.0, -1, "", "+2", "02", "１", 10 ** 78, "1" * 79):
            with self.assertRaises(ValueError):
                assess(v, q, "path_counts", maximum=value)
        for name, body in (("truth", {}), ("path_counts", {"maximum": 4, "other": 3}),
                           ("api_contracts", {"blocked": [_REF] * 65, "complete": True}),
                           ("api_contracts", {"blocked": [], "complete": 1})):
            with self.assertRaises(ValueError):
                assess(v, q, name, **body)
        bad = assess(v, ("d.py", 1, q[2]), "path_counts", maximum=0)
        self.assertFalse(bad["complete"])
        self.assertNotIn("comparison", bad)

    def test_cli_json_is_strict_and_never_loads_contract_paths(self):
        for text in ('null', '[]', '{"maximum":1,"maximum":0}', '{"x":{"a":2,"a":3}}',
                     '{"x":NaN}', '{"x":1e20}', '{"x":Infinity}', "{" + " " * 65536 + "}", "[[" * 6000):
            with self.assertRaises(ValueError):
                parse(text)
        _, (_, start, end) = selected("X.java", _SOURCE)
        args = ["inspect", "X.java", "--start", str(start), "--end", str(end), "--facts", "api_contracts"]
        with patch.object(Path, "read_bytes", autospec=True, return_value=_SOURCE.replace("§", "").encode()) as read:
            for file, complete in (("./X.java", True), ("absent.java", False)):
                value = json.dumps(dict(blocked=[dict(_REF, file=file)], complete=True))
                output = io.StringIO()
                with redirect_stdout(output):
                    self.assertEqual(main([*args, "--contract", value]), 0)
                answer = json.loads(output.getvalue())["facts"]["api_contracts"]
                self.assertIs(answer["complete"], complete)
                if complete:
                    self.assertEqual(answer["verdict"], "prohibited")
                    self.assertEqual(answer["evidence"][-1]["file"], "X.java")
            self.assertEqual([call.args for call in read.call_args_list], [(Path("X.java"),)] * 2)
            with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
                main([*args[:-1], "syntax,state", "--contract", "{}"])
            self.assertEqual(read.call_count, 2)
