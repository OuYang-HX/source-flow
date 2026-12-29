"""Public limits, review equivalence, and redaction of opt-in results."""
import json
import unittest

from jstring import Inspector
from jstring.inspection import SPECIALIZED
from jstring.review import review
from jstring.review_context import context_pages
from tests.test_state_review import record


def _screen(ext, raw, token, mode, *, show=False, previous=None):
    path = "Panel." + ext
    before = {path: previous if previous is not None else raw}
    return review(before, {path: raw}, [record(raw, token, path)],
                  captures="WIDTH", facts=mode, include_values=show)


class AdvancedTests(unittest.TestCase):
    def test_numeric_details_are_opt_in_only(self):
        values = [
            ("java", b"class Panel{int f(){return 2 << 713285;}}", b"2 << 713285", "shifts", "count"),
            ("java", b"class Panel{int f(){return 713285 / 7;}}", b"713285 / 7", "quotients", "numbers"),
            ("sql", b"SELECT 713285;", b"713285", "sql_logic", "value"),
        ]
        for ext, raw, token, name, numeric in values:
            for show in (False, True):
                with self.subTest(name=name, include_values=show):
                    report = _screen(ext, raw, token, name, show=show)
                    item, = report["items"]
                    answer = item["after"]["facts"][name]
                    self.assertTrue(answer["complete"], answer)
                    self.assertEqual(numeric in answer, show)
                    self.assertEqual("713285" in json.dumps(report), show)
                    self.assertNotIn(b"713285", next(context_pages(report)))

    def test_dynamic_domain_retains_review(self):
        src = b"function height(c){if(c || !c) return 2;return 1;}"
        report = _screen("js", src, b"c || !c", "guards")
        item, = report["items"]
        self.assertTrue(item["needsReview"])
        self.assertIn("after-guards-conditional-domain", item["reasons"])
        answer = item["after"]["facts"]["guards"]
        self.assertTrue(answer["complete"])
        self.assertNotIn("verdict", answer)
        self.assertNotIn("counts", answer)
        compact = json.loads(next(context_pages(report)))
        self.assertTrue(compact["items"][0]["after"]["facts"]["guards"]["assumptions"])

    def test_stable_static_domain_is_eligible_for_unchanged_review(self):
        src = b"class Panel {int f(boolean b){if(b || !b)return 1;return 2;}}"
        item, = _screen("java", src, b"b || !b", "guards", show=True)["items"]
        self.assertEqual(item["after"]["facts"]["guards"]["verdict"], "always-true")
        self.assertFalse(item["needsReview"])

    def test_caller_edges_track_both_ends_and_ignore_line_shifts(self):
        base = {"grid.py": b"def width(n):\n    return n+2\n",
                "page.py": b"import grid\n\ndef show():\n    return grid.width(4)\n"}
        for caller, changed in [(b"\n" + base["page.py"], False),
                                (base["page.py"].replace(b"(4)", b"(9)"), True)]:
            after = {**base, "page.py": caller}
            report = review(base, after, [record(base["grid.py"], b"n+2", "grid.py")],
                            facts="callers", captures="WIDTH")
            item, = report["items"]
            fact = item["after"]["facts"]["callers"]
            self.assertTrue(fact["complete"], fact)
            self.assertEqual(len(fact["edges"]), 1)
            self.assertEqual(item["needsReview"], changed, item)
            entries = json.loads(next(context_pages(report)))["items"]
            if changed:
                info = entries[0]["after"]["facts"]["callers"]
                self.assertEqual((info["edges"], info["depth"]), (1, 1))
            else:
                self.assertEqual(entries, [])

    def test_only_explicit_queries_warm_specialized_indexes(self):
        source = "def layout(a):\n    if a: return 1\n    return 2"
        view = Inspector({"a.py": source})
        start = source.index("if a") + 3
        standard = view.at("a.py", start, start + 1, facts="all")
        self.assertFalse(set(SPECIALIZED) & standard["facts"].keys())
        self.assertIsNone(view._special)
        self.assertIsNone(view._callers)
        self.assertIsNone(view._python)
        row = view.at("a.py", start, start + 1, facts="guards,binding")
        self.assertTrue(row["facts"]["binding"]["complete"])
        self.assertEqual(len(view._special), 1)
        self.assertIsNone(view._callers)
        row["facts"]["guards"]["evidence"].clear()
        self.assertTrue(view.at("a.py", start, start + 1, facts="guards")["facts"]["guards"]["evidence"])
        self.assertIsNone(view.updated({"a.py": source + "\n"})._special)

    def test_specialized_lru_is_bounded(self):
        raw = "\n".join(f"def f{i}(): return {i}" for i in range(160))
        inspector = Inspector({"p.py": raw})
        spans = [(n.start_byte, n.end_byte) for n in inspector.evaluator.root_of("p.py").named_children]
        data = inspector.at_many("p.py", spans, facts="conversions,shifts")
        self.assertEqual(len(data), 160)
        self.assertEqual(len(inspector._special), 128)

    def test_sql_null_and_absent_are_distinct(self):
        for condition, kind, rows in (("1", "null", 1), ("NULL", "no-row", 0)):
            raw = f"SELECT NULL FROM (SELECT 2) WHERE {condition};"
            result = Inspector({"a.sql": raw}).at("a.sql", 7, 11, facts="sql_logic")
            fact = result["facts"]["sql_logic"]
            self.assertEqual((fact["kind"], fact["rowCount"]), (kind, rows))
            self.assertEqual("value" in fact, bool(rows))
