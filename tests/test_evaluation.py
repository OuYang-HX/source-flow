"""Regression checks for the independent UI-string answer key and evaluator CLI."""
import io
import json
import runpy
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
main = runpy.run_path(str(ROOT / "evaluate.py"))["main"]


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = 'caption("private-caption")\ncaption(name)\n'
        (self.folder / "private.py").write_text(self.source, encoding="utf-8", newline="")
        self.manifest = self.folder / "labels.json"
        self.suite = {"sources": ["private.py"], "expected": {
            "private.py@8:25": ["private-caption"], "private.py@35:39": None,
        }}

    def invoke(self, expected_exit, *, default=False, raw=None):
        args = []
        if not default:
            self.manifest.write_text(raw if raw is not None else json.dumps({"suites": [self.suite]}),
                                     encoding="utf-8")
            args = ["--manifest", str(self.manifest)]
        out = io.StringIO()
        with redirect_stdout(out):
            status = main(args)
        self.assertEqual(status, expected_exit, out.getvalue())
        self.assertNotIn("private", out.getvalue())
        self.assertNotIn(self.folder.name, out.getvalue())
        return json.loads(out.getvalue())

    def record(self, expr):
        start = self.source.index(expr)
        span = {"text": expr, "range": {"byteOffset": {"start": start, "end": start + len(expr)}}}
        return {"file": "private.py", "language": "Python", **span,
                "metaVariables": {"single": {"LABEL": span}}}

    def matches(self, rows):
        self.suite.update(matches="rows.json", capture="LABEL")
        (self.folder / "rows.json").write_text(json.dumps(rows), encoding="utf-8")

    def test_default_expected_distribution(self):
        data = self.invoke(0, default=True)
        self.assertTrue(data["ok"])
        self.assertEqual(data["issues"], [])
        self.assertEqual(len(data["by_language"]), 11)
        self.assertEqual(data["overall"], {
            "total": 37, "kind_matches": 37, "exact": 37, "exact_rate": 1,
            "constant": 23, "finite": 5, "unknown": 9, "unknown_rate": 9 / 37,
            "wrong_constant": 0, "missing": 0, "unexpected": 0,
        })
        self.assertEqual(sum(s["total"] for s in data["by_language"].values()), 37)
        self.assertEqual(data["by_language"]["java"]["total"], 8)

    def test_paired_and_independent_labels(self):
        manifest = ROOT / "evaluation" / "paired" / "manifest.json"
        out = io.StringIO()
        with redirect_stdout(out):
            status = main(["--manifest", str(manifest)])
        self.assertEqual(status, 0, out.getvalue())
        data = json.loads(out.getvalue())
        self.assertEqual(data["overall"]["exact"], 25)
        self.assertEqual(data["overall"]["total"], 25)
        self.assertEqual(len(data["by_language"]), 8)

    def test_custom_manifest_and_reordered_records(self):
        self.assertEqual(self.invoke(0)["overall"]["unknown_rate"], .5)
        self.matches([self.record("name"), self.record('"private-caption"')])
        self.assertEqual(self.invoke(0)["by_language"]["python"]["exact"], 2)

    def test_constant_value_and_kind_regressions(self):
        self.suite["expected"]["private.py@8:25"] = ["wrong"]
        data = self.invoke(1)
        self.assertEqual(data["overall"]["wrong_constant"], 1)
        self.assertEqual(data["overall"]["kind_matches"], 2)
        self.assertEqual(data["overall"]["exact"], 1)
        self.assertEqual(data["issues"][0]["issue"], "value_set")
        self.suite["expected"]["private.py@8:25"] = None
        data = self.invoke(1)
        self.assertEqual(data["overall"]["wrong_constant"], 1)
        self.assertEqual(data["issues"][0]["issue"], "kind")

    def test_full_candidate_set_and_utf8_bytes(self):
        expr = '"甲" if compact else "乙"'
        (self.folder / "private.py").write_text(f"caption({expr})", encoding="utf-8")
        key = "private.py@8:" + str(8 + len(expr.encode()))
        self.suite["expected"] = {key: ["乙", "甲"]}
        self.assertEqual(self.invoke(0)["overall"]["finite"], 1)
        self.suite["expected"][key] = ["乙", "丙"]
        self.assertEqual(self.invoke(1)["overall"]["exact"], 0)

    def test_missing_and_extra_records(self):
        self.matches([self.record("name")])
        data = self.invoke(1)["overall"]
        self.assertEqual((data["missing"], data["unknown_rate"], data["exact_rate"]), (1, 1, .5))
        self.matches([])
        self.assertIsNone(self.invoke(1)["overall"]["unknown_rate"])
        self.matches([self.record("name"), self.record('"private-caption"')])
        del self.suite["expected"]["private.py@35:39"]
        self.assertEqual(self.invoke(1)["overall"]["unexpected"], 1)

    def test_missing_source_stale_or_duplicate_record_is_not_unknown(self):
        row = self.record("name")
        for rows in ([row, row], [dict(row, text="old")], [dict(row, language="Go")],
                     [dict(row, file="unlisted.py")], [dict(row, metaVariables={})]):
            with self.subTest(rows=rows):
                self.matches(rows)
                self.assertFalse(self.invoke(2)["ok"])
        self.matches([row])
        self.suite["sources"].append("missing.py")
        self.assertFalse(self.invoke(2)["ok"])

    def test_empty_string_is_a_constant_and_paths_are_manifest_relative(self):
        (self.folder / "private.py").write_text('caption("")', encoding="utf-8")
        self.suite["expected"] = {"private.py@8:10": [""]}
        self.assertEqual(self.invoke(0)["overall"]["constant"], 1)
        subdir = self.folder / "nested"
        subdir.mkdir()
        self.manifest = subdir / "more.json"
        self.suite["sources"] = ["../private.py"]
        self.suite["expected"] = {"../private.py@8:10": [""]}
        self.assertFalse(self.invoke(2)["ok"])

    def test_reject_invalid_input_and_duplicate_labels(self):
        for answer in [[], [1], ["a", "a"], "x"]:
            self.suite["expected"]["private.py@8:25"] = answer
            self.assertFalse(self.invoke(2)["ok"])
        self.suite["expected"] = {"private.py@9:25": None}
        self.assertFalse(self.invoke(2)["ok"])
        self.assertFalse(self.invoke(2, raw='{"suites":[],"suites":[]}')["ok"])
        self.suite["expected"] = {"private.py@0:1": None}
        (self.folder / "private.py").write_text("(", encoding="utf-8")
        self.assertFalse(self.invoke(2)["ok"])
