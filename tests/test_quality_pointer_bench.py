"""Check may-alias aggregation and the treatment of incomplete call snapshots."""

from pathlib import Path
import unittest
from unittest.mock import patch

from evaluation.quality import pointer_bench as bench


JAVA = b'''/* annotation \xff */
class Palette {
    static void paint() {
        Color ink = new Color();
        Color brush = ink;
        Color paper = new Color();
        Benchmark
            .test("ink", "{allocId:1, mayAlias:[brush,ink], notMayAlias:[paper],"
                  + "mustAlias:[brush,ink], notMustAlias:[paper]}");
        brush = paper;
    }
}
class Color {}
class Benchmark { static void test(String name, String answer) {} }
'''


def snapshot():
    return dict(complete=True, point="after-statement", pairs=[], variables=[
        dict(id=i, name=name, visible=True, objects=[i], unknown=False, other=False)
        for i, name in enumerate(["ink", "paper"])
    ])


class PointerBenchTests(unittest.TestCase):
    def test_blind_input_and_call_point_before_a_later_rebind(self):
        name = "Palette.java"
        masked, cases = bench.extract(name, JAVA)
        self.assertTrue(masked.isascii())
        self.assertEqual(len(masked), len(JAVA))
        self.assertNotIn(b"mayAlias", masked)
        self.assertNotIn(b'"ink"', masked)
        start, end = cases[0]["span"]
        self.assertTrue(masked[start:end].startswith(b"Benchmark"))
        self.assertTrue(masked[start:end].endswith(b")"))
        result = bench.evaluate({name: masked}, cases)
        self.assertEqual(result["inapplicable"], {"self": 1})
        self.assertEqual(result["counts"]["alias"]["alias"], 1, result)
        self.assertEqual(result["counts"]["distinct"]["distinct"], 1, result)

    def test_union_deduplication_and_conflict(self):
        rows = bench.labels("ink", (
            "{allocId:3,mayAlias:[ink],notMayAlias:[x,y,z,count],mustAlias:[y],notMustAlias:[t]},"
            "{allocId:9,mayAlias:[x],notMayAlias:[z],mustAlias:[],notMustAlias:[x]}"
        ), {"count"})
        actual = {row["peer"]: (row["expected"], row["scope"]) for row in rows}
        self.assertEqual(actual, {
            "ink": ("alias", "self"), "x": ("alias", "local"), "y": ("distinct", "conflict"),
            "z": ("distinct", "local"), "count": ("distinct", "primitive"),
        })
        self.assertEqual(len(rows), len(actual))
        with self.assertRaises(ValueError):
            bench.labels("x", "{allocId:1,mayAlias:[y]}", set())

    def test_null_and_fields_remain_inapplicable(self):
        for site, target, scope in (("NULLALLOC", "ink", "null"), ("allocId:1", "ink.rgb", "path")):
            with self.subTest(site=site):
                rows = bench.labels(target, "{" + site +
                                    ",mayAlias:[],notMayAlias:[x],mustAlias:[],notMustAlias:[]}", set())
                with patch("jstring.Inspector") as inspector:
                    report = bench.evaluate({}, [dict(file="T.java", target=target, peers=rows)])
                    inspector.assert_not_called()
                self.assertEqual(report["inapplicable"], {scope: 1})

    def test_absent_pair_requires_known_disjoint_objects(self):
        def outcome(fact):
            return bench.compare(fact, "ink", "paper")[0]

        self.assertEqual(outcome(snapshot()), "distinct")
        self.assertEqual(outcome(dict(snapshot(), complete=False)), "unknown")
        self.assertEqual(outcome(dict(snapshot(), point="exit")), "unknown")
        for changes in (dict(objects=[]), dict(objects=[1]), dict(unknown=True), dict(other=True)):
            fact = snapshot()
            fact["variables"][0].update(changes)
            self.assertEqual(outcome(fact), "unknown")
        fact = snapshot()
        fact["variables"].append(dict(fact["variables"][0], id=5))
        self.assertEqual(outcome(fact), "unmatched")
        fact["variables"][-1]["visible"] = False
        fact["pairs"] = [dict(left=1, right=0, relation="may")]
        self.assertEqual(outcome(fact), "alias")

    def test_input_drift_and_query_failure(self):
        with patch.object(Path, "read_bytes", return_value=b"edited"):
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                bench.verified(Path("."))
        masked, cases = bench.extract("T.java", JAVA)
        with patch("jstring.Inspector", side_effect=RuntimeError("snapshot failed")):
            report = bench.evaluate({"T.java": masked}, cases)
        self.assertEqual(report["counts"]["alias"]["error"], 1)
        self.assertEqual(report["counts"]["distinct"]["error"], 1)
