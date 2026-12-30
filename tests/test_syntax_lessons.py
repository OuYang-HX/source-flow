import hashlib
import importlib.util
import json
import unittest
from pathlib import Path

from evaluation.cwe.suite import Member, SuiteCase

_module = Path(__file__).resolve().parents[1] / "evaluation/quality/syntax_lessons.py"
_spec = importlib.util.spec_from_file_location("syntax_lessons", _module)
lessons = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(lessons)


class RegistrationTest(unittest.TestCase):
    def row(self, lines=(2,), extra=""):
        parser = lessons.Parser(lessons.Language(lessons.tree_sitter_java.language()))
        src = ("class A { /*字*/\nvoid bad() {}\nvoid good1() {}\nvoid good() {}"
               + extra + "}").encode()
        case = SuiteCase(1, 193, (Member("CWE193_Demo__x_01.java", lines),))
        row = lessons._case(case, (parser.parse(src).root_node,))
        first = row["files"][0]["methods"][0]
        self.assertEqual(src[first["start_byte"]:first["end_byte"]], b"void bad() {}")
        return row

    def test_boundaries(self):
        row = self.row()
        self.assertEqual(row["reasons"], [])
        self.assertEqual([m["label"] for m in row["files"][0]["methods"]], [True, False, None])
        self.assertIn("missing_annotation", self.row(())["reasons"])
        self.assertIn("annotation_unconfirmed", self.row((2, 3))["reasons"])
        self.assertIn("ambiguous_declaration", self.row(extra="void good1(int n) {}")["reasons"])

    def test_whole_group(self):
        group = lessons._group(193, [self.row(), self.row(())])
        self.assertFalse(group["eligible"])
        self.assertEqual(group["counts"]["cases"], 2)
        self.assertFalse(lessons._group(193, [])["eligible"])

    def test_frozen(self):
        raw = lessons.RESULT.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), "4bf00a22a2778f059ce76263b7d76561c1805fbad5b7d4a24705188f71c13585")
        groups = json.loads(raw)["groups"]
        self.assertEqual(tuple(g["cwe"] for g in groups), lessons.GROUPS)
        for g in groups:
            self.assertEqual(g, lessons._group(g["cwe"], g["cases"]))
