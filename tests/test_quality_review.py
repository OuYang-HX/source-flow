"""End-to-end privacy and laziness of opt-in classroom facts."""
import json
import unittest

from jstring import Inspector
from jstring.inspection import DEFAULT_FACTS, FACTS, SPECIALIZED, STANDARD, select_facts
from jstring.review import review
from jstring.review_context import context_pages
from tests.test_state_review import record


def report(source, token, mode, include=False):
    file = "View.java"
    return review({}, {file: source}, [record(source, token)], captures="WIDTH", facts=mode,
                  include_values=include)


class QualityReviewTests(unittest.TestCase):
    def test_specialized_graphs_are_opt_in_and_incomplete_answers_retain_review(self):
        self.assertEqual(select_facts("all"), STANDARD)
        self.assertEqual(len(STANDARD), 16)
        self.assertEqual(select_facts("full"), FACTS)
        src = b"class View { int size(int x){ return x+3; } }"
        view = Inspector({"View.java": src})
        start = src.index(b"x+3")
        standard = view.at("View.java", start, start + 3, facts="all")["facts"]
        self.assertFalse(set(standard).intersection(SPECIALIZED))
        self.assertIsNone(view._dependencies)
        full = view.at("View.java", start, start + 3, facts="full")["facts"]
        self.assertEqual(set(full), set(FACTS))
        self.assertEqual({k: full[k] for k in STANDARD}, standard)
        self.assertIsNotNone(view._dependencies)
        item, = review({"View.java": src}, {"View.java": src}, [record(src, b"x+3")],
                       captures="WIDTH", facts="full")["items"]
        self.assertTrue(item["needsReview"])
        self.assertIn("after-conversions-incomplete", item["reasons"])

    def test_numeric_conversions_are_redacted_unless_enabled(self):
        raw = b"class View { byte width(){ int pad=1723481; return (byte)pad;} }"
        for show in (True, False):
            item = report(raw, b"(byte)pad", "conversions", show)
            facts = item["items"][0]["after"]["facts"]["conversions"]
            self.assertTrue(facts["complete"], facts)
            self.assertEqual(facts["preservation"], "none")
            self.assertEqual("input" in facts, show)
            self.assertEqual("output" in facts, show)
            self.assertEqual("1723481" in json.dumps(item), show)
            data = next(context_pages(item))
            self.assertIn(b'"preservation":"none"', data)
            self.assertNotIn(b"1723481", data)

    def test_no_scalar_literal_or_alias_names_in_compact_handoff(self):
        raw = b"""class View {
          int width(int a, int b){
            int privateDimension=a;
            if(privateDimension<b) { if(b<a) return 1234111; }
            return 0;
          }
        }"""
        settings = "relations,slice,initialization,obligations,dependencies,identities"
        hidden = report(raw, b"b<a", settings)
        sides = hidden["items"][0]["after"]["facts"]
        self.assertNotIn("value", sides["relations"])
        self.assertIs(report(raw, b"b<a", settings, True)["items"][0]["after"]["facts"]
                      ["relations"]["value"], False)
        compact = next(context_pages(hidden))
        self.assertNotIn(b"privateDimension", compact)
        self.assertNotIn(b"1234111", compact)
        summary = json.loads(compact)["items"][0]["after"]["facts"]
        self.assertGreater(summary["relations"]["proofSteps"], 0)
        self.assertEqual(summary["slice"]["parameters"], 2)
        self.assertEqual(summary["initialization"]["uses"], 2)
        self.assertEqual(summary["dependencies"]["componentSize"], 1)

    def test_unsupported_groups_keep_a_compact_unknown(self):
        raw = {"a.c": b"int f(int n){return n;}"}
        data = next(context_pages(review({}, raw, facts="dependencies")))
        info = json.loads(data)["items"][0]["after"]["facts"]["dependencies"]
        self.assertNotIn("componentSize", info)
        self.assertIsNone(info["cyclic"])
        self.assertFalse(info["complete"])

    def test_local_slice_does_not_activate_other_passes(self):
        src = "def f(w):\n    right=w+1\n    return right"
        view = Inspector({"a.py": src})
        pos = src.rindex("right")
        base = view.at("a.py", pos, pos + 5)
        self.assertEqual(tuple(base["facts"]), DEFAULT_FACTS)
        row = view.at("a.py", pos, pos + 5, facts="slice")
        self.assertTrue(row["facts"]["slice"]["complete"])
        for name in ("_dataflow", "_aliases", "_resolver", "_dependencies", "_roles"):
            self.assertIsNone(getattr(view, name))
