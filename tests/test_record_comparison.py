"""Source-only component matching on small local layout records."""
from copy import deepcopy
from dataclasses import replace
import json
import unittest

from evaluation.quality import record_comparison as trial
from jstring import Inspector
from jstring.dataflow import DataFlow
from jstring.record_comparison import RecordContract, describe
from jstring.structure import enclosing
from jstring.typed_calls import TypedCalls


_FILE = "Frame.java"
_DECL = "record Frame(int inset, int gutter, boolean filled)"
_EQ = "a.inset() == b.inset() && a.gutter() == b.gutter() && b.filled() == a.filled()"


def _source(expr, header=_DECL, *, inside=True, members="", prefix="", before=""):
    body = "static boolean aligned(final Frame a, Frame b) {\n  " + before + "return " + expr + ";\n}"
    helper = "" if inside else "}\nfinal class Arrange {"
    return "// 边框\n" + prefix + header + " {\n" + members + helper + "\n" + body + "\n}"


def _select(source, term=_EQ, extra=None):
    view = Inspector({_FILE: source, **(extra or {})})
    ev = view.evaluator

    def exact(fragment):
        start = source.encode().index(fragment.encode())
        node = ev.exact_node(_FILE, start, start + len(fragment.encode()))
        assert node is not None, ev.source_error(_FILE)
        return node

    selected = exact(term)
    flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)
    return ((flow, _FILE, selected, view._unit(enclosing(selected), "java")),
            RecordContract(_FILE, selected, exact("Frame"), True, True))


def _query(expr=_EQ, **kwargs):
    ctx, contract = _select(_source(expr, **kwargs), expr)
    return describe(*ctx, contract=contract)


class RecordComparisons(unittest.TestCase):
    def unknown(self, result):
        self.assertTrue(result["reasons"])
        self.assertEqual(result, dict(complete=False, kind="unknown", evidence=[], reasons=result["reasons"],
                                      assumptions=[]))

    def test_explicit_scope(self):
        source = _source(_EQ)
        ctx, contract = _select(source)
        other, stale = _select(source)
        self.unknown(describe(*ctx))
        for bad in ({}, stale, replace(contract, record=stale.record),
                    replace(contract, expression=stale.expression), replace(contract, record=contract.expression),
                    replace(contract, non_null=1), replace(contract, all_components=1),
                    replace(contract, non_null=False), replace(contract, all_components=False),
                    replace(contract, file="Sheet.java")):
            self.unknown(describe(*ctx, contract=bad))
        self.unknown(describe(*ctx[:3], other[3], contract=contract))
        for term in ("a.inset()", "a.inset() == b.inset()", "return " + _EQ + ";", "Frame"):
            nested, bad = _select(source, term)
            self.unknown(describe(*nested, contract=bad))
        for extra in ("class More {}", "class Broken {"):
            ctx, contract = _select(source, extra={"More.java": extra})
            self.unknown(describe(*ctx, contract=contract))

    def test_permutation_with_fixed_point_and_reversed_operands(self):
        expr = "((b.gutter() == (a).inset) && a.filled == (b.filled())\n    & b.inset == a.gutter())"
        source = _source(expr)
        result = _query(expr)
        self.assertEqual(result["status"], "wrong-pairing")
        self.assertEqual((result["missing"], result["wrongPairs"]), ([], [1, 3]))
        sites = result["evidence"]
        self.assertEqual([(s["first"]["component"], s["second"]["component"]) for s in sites[-3:]],
                         [(1, 2), (3, 3), (2, 1)])

        def spelling(site):
            start, end = (site["byteOffset"][k] for k in ("start", "end"))
            self.assertEqual(site["line"], source.encode()[:start].count(b"\n") + 1)
            self.assertEqual(site["file"], _FILE)
            return source.encode()[start:end].decode()

        self.assertEqual([spelling(s) for s in sites[:6]], ["Frame", "inset", "gutter", "filled", "a", "b"])
        self.assertEqual(spelling(sites[-3]), "b.gutter() == (a).inset")
        self.assertEqual(spelling(sites[-3]["first"]), "inset")
        self.assertEqual(spelling(sites[-3]["second"]), "gutter")
        self.assertEqual(spelling(sites[-1]), "b.inset == a.gutter()")
        for text in ("inset", "gutter", "filled", "边框", "aligned", "return "):
            self.assertNotIn(text, json.dumps(result, ensure_ascii=False))

    def test_diagonal(self):
        self.assertEqual(_query("b.gutter() == a.gutter")["missing"], [1, 3])
        self.assertEqual(_query("b.filled == a.filled && b.inset == a.inset")["status"], "missing-components")
        self.assertEqual(_query(inside=False)["status"], "all-components")
        expr = "a.inset == b.inset /* guide */ & a.gutter() == b.gutter() && a.filled() == b.filled"
        self.assertEqual(_query(expr, prefix="public ")["status"], "all-components")
        self.unknown(_query(expr, inside=False))

    def test_ambiguous_or_unsupported_endpoints(self):
        for expr in ("a.inset == b.gutter", "a.inset == a.gutter", "a.inset == b.inset & b.inset == a.gutter",
                     "a.filled == b.filled && a.filled == b.filled", "a.inset == b.inset && a.gutter == b.inset",
                     "a.inset == b.inset || a.gutter == b.gutter", "a.filled() == true", "a == b",
                     _EQ + " && a.inset() == b.inset()", _EQ + " && a.aligned(a,b)",
                     "a.inset() == b.inset(1)", "a.inset() == t.inset()", "a.filled != b.filled"):
            with self.subTest(expr=expr):
                self.unknown(_query(expr))

    def test_explicit_members_and_obscured_state(self):
        for members in ("public int inset() { return gutter; }", "Frame { gutter = inset; }",
                        "static class View {}", "static int other = 1;"):
            self.unknown(_query(members=members))
        for prefix in ("package demo; ", "import art.*; ", "@Demo ", "// x\\y\n"):
            self.unknown(_query(prefix=prefix))
        for before in ("a = b; ", "if (a == null) return false; "):
            self.unknown(_query(before=before))

    def test_primitive_types(self):
        for typ in ("byte", "int", "short", "char", "long", "boolean"):
            with self.subTest(typ=typ):
                decl = _DECL.replace("int ", typ + " ")
                self.assertEqual(_query(header=decl)["status"], "all-components")
        for typ in ("double", "float", "String", "Integer", "int[]"):
            self.unknown(_query(header=_DECL.replace("int ", typ + " ")))
        expr = "b.gutter == a.inset && a.gutter == b.inset && a.filled == b.filled"
        self.unknown(_query(expr, header=_DECL.replace("int inset", "long inset")))

    def test_budgets(self):
        decl = "record Frame(" + ",".join(f"int d{i}" for i in range(12)) + ")"
        expr = " && ".join(f"a.d{i} == b.d{i}" for i in range(12))
        self.assertEqual(_query(expr, header=decl)["status"], "all-components")
        self.unknown(_query(expr, header=decl[:-1] + ",int d12)"))
        self.unknown(_query(prefix=" " * 16384))
        self.unknown(_query("(" * 65 + _EQ + ")" * 65))

    def test_registered_oracle_and_scoring(self):
        self.assertEqual(trial.witnesses(2, [(0, 0), (1, 1)]), (False, False))
        self.assertEqual(trial.witnesses(2, [(0, 0)]), (True, False))
        self.assertEqual(trial.witnesses(2, [(0, 1), (1, 0)]), (True, True))
        inputs, labels = trial.freeze()
        self.assertEqual((trial.digest(inputs), trial.digest(labels)), (trial.INPUTS, trial.LABELS))
        self.assertEqual(trial.summary(inputs, labels)["expected"],
                         {"unknown": 264, "wrong-pairing": 29, "all-components": 27, "missing-components": 22})
        expected = next(row["expected"] for row in labels if row["expected"])
        changed = deepcopy(expected)
        changed["evidence"][-1]["second"]["byteOffset"]["end"] -= 1
        self.assertEqual(trial.project(expected, dict(answer=changed)), "evidence-mismatch")
        self.assertEqual(trial.project(None, dict(answer=expected)), "unexpected")
        with self.assertRaises(ValueError):
            trial.score(labels, dict(inputs=trial.INPUTS, rows=[]))


if __name__ == "__main__":
    unittest.main()
