"""Behavior at the boundaries of review and local literal optimizations."""
import json
import unittest
from unittest.mock import patch

from jstring.review import review
from jstring.scalar import scalar
from tests.test_scalar import expression


class ReviewAllocationTests(unittest.TestCase):
    def test_json_budget_also_applies_to_short_primitives(self):
        for expr, expected in (("True", True), ("None", None), ('"a"', "a"), ("-9007199254740991", -9007199254740991)):
            node = expression("python", expr)
            limit = len(json.dumps(expected).encode())
            for cap in (limit - 1, limit, 8192):
                with self.subTest(expr=expr, cap=cap), patch("jstring.scalar._MAX_BYTES", cap):
                    fact = scalar(node, "python")
                    self.assertEqual(fact["complete"], cap >= limit)
                    if cap < limit:
                        self.assertEqual(fact["reasons"], ["scalar result size limit exceeded"])
                    else:
                        self.assertEqual(fact["value"], expected)

    def test_escaped_bindings_and_unicode_still_check_encoded_size(self):
        node = expression("python", "label")
        for value in ("\\\"\n\0", "颜色", "🌱", "a" * 1024):
            binding = dict(complete=True, kind="string", value=value)
            limit = len(json.dumps(value, ensure_ascii=False).encode())
            for cap in (limit - 1, limit, 8192):
                with self.subTest(cap=cap), patch("jstring.scalar._MAX_BYTES", cap):
                    fact = scalar(node, "python", bindings={"label": binding})
                    self.assertEqual(fact["complete"], cap >= limit)
        bad = dict(complete=True, kind="string", value="\ud800")
        self.assertFalse(scalar(node, "python", bindings={"label": bad})["complete"])

    def test_local_name_chains_across_files_and_unresolved_queries(self):
        files = {"first.py": b"def paint():\n    width = 42\n    total = width\n    return total\n",
                 "other.py": b"def paint(total):\n    return total\n",
                 "third.py": b"def paint():\n    total = 10 + 11\n    return total\n"}
        rows = []
        for file, data in files.items():
            start = data.rindex(b"total")
            span = dict(text="total", range={"byteOffset": dict(start=start, end=start + 5)})
            rows.append(dict(span, file=file, ruleId="reading", metaVariables={"single": {"X": span}}))
        for order in (rows, rows[::-1]):
            result = review(files, files, order, captures="X", before_records=rows,
                            facts="symbols,value", include_values=True)
            facts = {r["file"]: r["after"]["facts"]["value"] for r in result["items"]}
            self.assertEqual(facts["first.py"]["value"], 42)
            self.assertEqual(len(facts["first.py"]["definitions"]), 2)
            self.assertFalse(facts["other.py"]["complete"])
            self.assertEqual(facts["third.py"]["value"], 21)
            self.assertEqual(result["summary"]["needsReview"], 1)

    def test_positions_are_independent_even_inside_an_arbitrary_literal(self):
        from jstring.inspection import _detach

        for point in (dict(line=1, byteOffset=dict(start=0, end=1)),
                      dict(line=1, byteOffset=dict(start=[], end=1)),
                      dict(line=1, byteOffset=dict(start=0, end=1, extra=[])),
                      dict(line=[], byteOffset=dict(start=0, end=1)),
                      dict(line=1, byteOffset=dict(start=0, end=1), extra={})):
            original = json.dumps(point)
            copy = _detach({"value": point})["value"]
            self.assertEqual(copy, point)
            self.assertIsNot(copy["byteOffset"], point["byteOffset"])
            copy["byteOffset"]["end"] = 55
            for data in (copy, copy["byteOffset"]):
                for value in data.values():
                    if type(value) is list:
                        value.append("other")
                    if type(value) is dict:
                        value["note"] = 3
            self.assertEqual(json.dumps(point), original)

    def test_multiple_rules_resolve_interval_once_per_file(self):
        from jstring.engine import Evaluator

        files = {"one.py": b"w = 32\n", "two.py": b"w = 11\n"}
        rows = []
        for name, source in files.items():
            point = dict(text=source[4:6].decode(), range={"byteOffset": dict(start=4, end=6)})
            rows.extend(dict(point, file=name, ruleId=key, metaVariables={"single": {"X": point}})
                        for key in ("shade", "width"))
        original = Evaluator.exact_node
        resolved = []

        def lookup(ev, file, start, end):
            resolved.append((file, start, end))
            return original(ev, file, start, end)

        with patch.object(Evaluator, "exact_node", lookup):
            outcome = review(files, files, rows, captures="X", before_records=rows, facts="value",
                             include_values=True)
        self.assertCountEqual(resolved, [(file, 4, 6) for file in files])
        self.assertEqual([x["after"]["facts"]["value"]["value"] for x in outcome["items"]], [32, 32, 11, 11])
