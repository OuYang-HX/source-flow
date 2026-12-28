"""Public entry points, report isolation and snapshot cache bounds."""
import json
from pathlib import Path
import unittest

from jstring import Inspector
from jstring.inspection import DEFAULT_FACTS, STRUCTURAL, select_facts
from jstring.review import review
from jstring.review_context import context_pages


class ExtendedFactsTests(unittest.TestCase):
    def test_parameter_role_changes_reach_an_unchanged_caller(self):
        old = {"panel.py": b"from metrics import pick\ndef width(gap, border):\n    return pick(border, gap)\n",
               "metrics.py": b"def pick(a, b):\n    return a\n"}
        new = {**old, "metrics.py": old["metrics.py"].replace(b"return a", b"return b")}
        report = review(old, new, facts="parameters")
        item, = [r for r in report["items"] if r["file"] == "panel.py"]
        self.assertEqual(item["status"], "impacted")
        self.assertEqual(item["reasons"], ["parameters-changed"])
        for side, expected in (("before", [1]), ("after", [0])):
            roles = item[side]["facts"]["parameters"]
            self.assertEqual(roles["valueParameters"], expected)
            self.assertEqual(roles["unusedParameters"], [])  # Both arguments are syntactically read.
            self.assertEqual(roles["calls"][0]["file"], "metrics.py")
        page = json.loads(next(context_pages(report)))
        short, = [r for r in page["items"] if r["file"] == "panel.py"]
        fact = short["after"]["facts"]["parameters"]
        self.assertEqual(fact["valueParameters"], [0])
        self.assertEqual(fact["evidence"], [["metrics.py", 1]])
        self.assertNotIn("calls", fact)

    def test_public_sample_and_lazy_defaults(self):
        root = Path(__file__).resolve().parents[1] / "examples" / "interproc"
        files = {p.name: p.read_bytes() for p in root.glob("*.java")}
        inspector = Inspector(files)
        self.assertEqual(tuple(inspector.at_position("Panel.java", 12, 16, unit=True)["facts"]), DEFAULT_FACTS)
        self.assertEqual(tuple(review(files, files)["analyses"]), STRUCTURAL)
        self.assertIsNone(inspector._resolver)
        width = inspector.at_position("Panel.java", 9, 16, facts="interproc", unit=True)["facts"]["interproc"]
        roles = inspector.at_position("Layout.java", 4, 16, facts="parameters", unit=True)["facts"]["parameters"]
        preview = inspector.at_position("Panel.java", 16, 11, facts="all", unit=True)["facts"]
        self.assertEqual(tuple(preview), select_facts("all"))
        self.assertEqual(width["value"], [7])
        self.assertEqual((roles["valueParameters"], roles["conditionParameters"], roles["unusedParameters"]),
                         ([0, 1], [2], [3]))
        self.assertTrue(preview["aliases"]["complete"])
        self.assertFalse(preview["interproc"]["complete"])
        self.assertFalse(preview["parameters"]["complete"])
        self.assertEqual(preview["aliases"]["mutations"][0]["affected"], [0, 2])
        after = {**files, "Layout.java": files["Layout.java"].replace(b"return primary;", b"return new Row();")}
        report = review(files, after, facts="aliases")
        panel, = [i for i in report["items"] if i["after"]["scope"] == ["Panel", "preview"]]
        self.assertEqual(panel["status"], "impacted")
        self.assertEqual(panel["after"]["facts"]["aliases"]["mutations"][0]["affected"], [2])

    def test_exit_cache_is_bounded_and_detaches_nested_results(self):
        sources = {"view.py": "def keep(a):\n    return a\n" + "".join(
            f"def layout{i}():\n    a = {{}}\n    b = keep(a)\n    return b\n" for i in range(270))}
        inspector = Inspector(sources)

        def query(i):
            return inspector.at_position("view.py", 3 + i * 4, 6, facts="aliases", unit=True)["facts"]["aliases"]

        first = query(0)
        for i in range(270):
            self.assertTrue(query(i)["complete"])
        cache = inspector._aliases
        self.assertLessEqual(len(cache._analyses), 32)
        self.assertLessEqual(len(cache._reports), 256)
        self.assertLessEqual(cache._weight, 4096)
        self.assertEqual(query(0), first)
        result = query(0)
        result["callSites"][0]["inputs"][0]["objects"].clear()
        result["objects"][0]["byteOffset"]["start"] = -1
        result["pairs"].clear()
        result["calls"][0]["file"] = "changed"
        self.assertEqual(query(0), first)
        self.assertIsNone(inspector.updated(sources)._aliases)

    def test_unmodeled_sql_roles_leave_the_structural_query_available(self):
        i = Inspector({"panel.sql": "SELECT 3 AS width;"})
        facts = i.at_position("panel.sql", 1, 1, facts="syntax,parameters,interproc,aliases", unit=True)["facts"]
        self.assertTrue(facts["syntax"]["complete"])
        for key in ("parameters", "interproc", "aliases"):
            self.assertFalse(facts[key]["complete"])
            self.assertTrue(facts[key]["reasons"])
