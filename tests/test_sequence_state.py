"""End-to-end queries over inert teaching snippets, without building any input."""
import json
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Request, Reason
from jstring.inspection import select_facts
from jstring.review import _Site
from jstring.review_context import _fact_summary


FACT = "sequence_state"
PREFIX = {"require": "length-prefix"}
PY = "def draw():\n a=[2,0,9]\n b=a\n b[0]=a[2]\n a[2]=0\n return a[0]\n"
GO = "package p\nfunc draw() int {a:=[3]int{2,0,9}; b:=a; b[0]=a[2];a[2]=0;return a[0]}\n"


def example(code=PY, file="art.py", text="a[0]"):
    data = code.encode()
    start = data.rindex(text.encode())
    return Inspector({file: code}), (file, start, start+len(text.encode()), FACT)


def part(decision):
    return decision.answer["facts"][FACT]


def source(item, code):
    span = item["byteOffset"]
    return code.encode()[span["start"]:span["end"]].decode()


class SequenceTest(TestCase):
    def test_slot_source_survives_later_edit(self):
        for file, code in [("art.py", "# 画\n" + PY), ("art.go", GO.replace("[3]int", "[]int"))]:
            view, key = example(code, file)
            row = part(view.decide(Request(*key)))
            self.assertEqual(row["storage"], "shared")
            self.assertEqual((row["initial"], row["final"]), ([2, 0, 9], [9, 0, 0]))
            self.assertEqual(row["value"], 9)
            self.assertEqual([source(n, code) for n in row["aliasDeclarations"]], ["a", "b"])
            self.assertEqual([source(n, code) for n in row["origin"]],
                             ["return a[0]", "b[0]=a[2]", "9"])
            self.assertEqual([source(n, code) for n in row["writes"]], ["b[0]=a[2]", "a[2]=0"])
            self.assertIsNone(view._dataflow)
            self.assertIsNone(view._resolver)
        self.assertNotIn(FACT, select_facts("all"))

    def test_value_copy_cuts_off_later_writes(self):
        for code, file in [(GO, "paper.go"),
                           ("fn draw() -> i32 {let mut a=[2,0,9]; let mut b=a; b[0]=a[2]; "
                            "a[2]=0; return a[0];}", "paper.rs")]:
            view, key = example(code, file)
            row = part(view.decide(Request(*key, PREFIX)))
            self.assertEqual((row["storage"], row["comparison"]), ("value", "matches"))
            self.assertEqual([source(n, code) for n in row["aliasDeclarations"]], ["a"])
            self.assertEqual((row["initial"], row["final"], row["value"]), ([2, 0, 9], [2, 0, 0], 2))
            self.assertEqual([source(n, code) for n in row["origin"]][-1], "2")
        copied = GO.replace("b:=a", "a[2]=5;b:=a").replace("return a", "return b")
        v, k = example(copied, "picture.go", "b[0]")
        b = part(v.decide(Request(*k)))
        self.assertEqual((b["initial"], b["final"]), ([2, 0, 5], [5, 0, 5]))
        self.assertEqual(source(b["allocation"], copied), "b:=a")
        self.assertEqual([source(n, copied) for n in b["origin"]][-2:], ["a[2]=5", "5"])

    def test_independent_criteria_and_cache(self):
        view, key = example()
        contracts = [None, PREFIX, {"marker": 0, "require": "no-loss"},
                     {"marker": 0, "require": "no-gain"}, {"marker": 9, "require": "preserve"}]
        from jstring.sequence_state import _query
        with patch("jstring.sequence_state._query", wraps=_query) as run:
            items = view.decide_many(Request(*key, c) for c in contracts)
            self.assertEqual(run.call_count, 1)
        self.assertEqual([part(d)["comparison"] for d in items],
                         ["unrequested", "differs", "matches", "differs", "matches"])
        self.assertEqual([d.reason for d in items], [Reason.SOLVED] * 5)
        for d in items:
            self.assertNotIn("marker", part(d))
        part(items[0])["initial"].clear()
        part(items[0])["origin"][-1]["byteOffset"].clear()
        self.assertEqual(part(items[1])["initial"], [2, 0, 9])
        self.assertEqual(part(view.decide(Request(*key)))["initial"], [2, 0, 9])
        self.assertEqual(view.assess(*key[:3], fact=FACT, contract=PREFIX), items[1].answer)
        changed = view.updated({"art.py": PY.replace(",9]", ",8]")})
        self.assertEqual(part(changed.decide(Request(*key)))["value"], 8)
        self.assertEqual(part(view.decide(Request(*key)))["value"], 9)

    def test_literal_projection_has_no_mutations(self):
        view, key = example("SELECT 2,4,7;", "art.sql", "SELECT 2,4,7")
        answer = part(view.decide(Request(*key, PREFIX)))
        self.assertEqual(answer["comparison"], "matches")
        self.assertEqual(answer["storage"], "projection")
        self.assertEqual(answer["final"], [2, 4, 7])
        self.assertNotIn("initial", answer)
        outcome = view.decide(Request(*key, {"require": "no-loss", "marker": 4}))
        self.assertEqual(outcome.reason, Reason.UNSUPPORTED)
        self.assertEqual(part(view.decide(Request(*key)))["comparison"], "unrequested")

    def test_unsupported_does_not_guess(self):
        for code in (PY.replace("b=a", "b=a[:]"), PY.replace("b=a", "a=a"),
                     PY.replace("a[2]=0", "a[2]=a[1]+2"), PY.replace("9]", "40000]"),
                     PY.replace("a[2]=0", "a[2]=v[0]"), PY.replace("b=a", "b=f(a)")):
            view, key = example(code)
            r = view.decide(Request(*key, PREFIX))
            self.assertEqual(r.reason, Reason.UNSUPPORTED)
            self.assertEqual(part(r)["comparison"], "unknown")
            self.assertFalse({"final", "value", "initial"}.intersection(part(r)))
        large = PY.replace("[2,0,9]", "[" + ",".join("0" for _ in range(65)) + "]")
        view, key = example(large)
        self.assertEqual(view.decide(Request(*key)).reason, Reason.EXHAUSTED)
        for contract in [{}, {"marker": True, "require": "preserve"}, {"marker": 2},
                         {"require": "length-prefix", "marker": 1},
                         {"require": "no-loss", "marker": 32768}]:
            self.assertEqual(view.decide(Request(*key, contract)).reason, Reason.INVALID_INPUT)
        with patch("jstring.sequence_state._query", side_effect=ValueError("internal")):
            with self.assertRaisesRegex(ValueError, "internal"):
                view.decide(Request(*key))

    def test_hide_values_for_default_review(self):
        code = PY.replace(",9]", ",12345]")
        view, key = example(code)
        d = view.decide(Request(*key, {"marker": 0, "require": "no-gain"}))
        site = _Site(key[0], None, "cell", key[1:3], key[1:3], facts=d.answer["facts"],
                     language="python", line=6)
        for summary in (site.render(False), _fact_summary(site.render(True))):
            facts = summary["facts"][FACT]
            self.assertEqual(facts["comparison"], "differs")
            self.assertFalse({"value", "initial", "final", "finalCount", "index"}.intersection(facts))
            self.assertNotIn("12345", json.dumps(summary))
        self.assertEqual(site.render(True)["facts"][FACT]["value"], 12345)
