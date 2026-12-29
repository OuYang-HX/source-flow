"""Comparison contracts on hand-built Java declarations. No execution."""
from copy import deepcopy
import json
import unittest

from evaluation.quality import comparison_methods as trial
from jstring import Inspector
from jstring.comparison_methods import ComparisonContract, describe
from jstring.dataflow import DataFlow
from jstring.structure import enclosing
from jstring.typed_calls import TypedCalls


_FILE = "Page.java"
_METHOD = "public boolean equals(Object input) { return this == input; }"
_CODE = "public final int hashCode() { return 8; }"


def _source(body):
    return "// 布局\nfinal class Label {\n" + body + "\n}"


def _select(source, name="Label", extra=None):
    view = Inspector({_FILE: source, **(extra or {})})
    ev = view.evaluator
    start = source.encode().index(name.encode())
    node = ev.exact_node(_FILE, start, start + len(name.encode()))
    assert node is not None, ev.source_error(_FILE)
    flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)
    return flow, _FILE, node, view._unit(enclosing(node), "java")


def _query(source, *args, **kwargs):
    context = _select(source, *args, **kwargs)
    return describe(*context, contract=ComparisonContract(_FILE, context[2], True))


class DirectComparisonMethods(unittest.TestCase):
    def unknown(self, answer):
        self.assertTrue(answer["reasons"])
        self.assertEqual(answer, dict(complete=False, kind="unknown", evidence=[],
                                      assumptions=[], reasons=answer["reasons"]))

    def test_explicit_snapshot_and_persistence(self):
        source = _source(_METHOD + _CODE)
        ctx = _select(source)
        self.unknown(describe(*ctx))
        for bad in (False, 1, "persistent", None):
            self.unknown(describe(*ctx, contract=ComparisonContract(_FILE, ctx[2], bad)))
        for contract in (ComparisonContract(_FILE, _select(source)[2], True),
                         ComparisonContract("Other.java", ctx[2], True),
                         ComparisonContract(_FILE, ctx[3].node, True), {}):
            self.unknown(describe(*ctx, contract=contract))
        self.unknown(_query(source, "equals"))
        self.unknown(_query(source, extra={"Other.java": "final class Other {}"}))

    def test_all_four_presence_states(self):
        for body, missing in (("", ["equals", "hashCode"]), (_CODE, ["equals"]),
                              (_METHOD, ["hashCode"]), (_METHOD + _CODE, [])):
            outcome = _query(_source(body))
            self.assertEqual(outcome["missing"], missing)
            self.assertEqual(outcome["status"], "missing-declaration" if missing else "both-declared")

    def test_overloads_and_coordinates(self):
        source = _source("public int hashCode(int scale) { return scale; }\n"
                         "public boolean equals(Label other) { return false; }\n"
                         "@Override public boolean equals(final java.lang.Object arg) { return true; }\n"
                         "@java.lang.Override " + _CODE)
        answer = _query(source)
        self.assertTrue(answer["complete"])
        self.assertEqual(answer["missing"], [])
        methods = answer["evidence"][1:]
        self.assertEqual([(r["role"], r["arity"], r["matches"]) for r in methods],
                         [("hashCode", 1, False), ("equals", 1, False), ("equals", 1, True), ("hashCode", 0, True)])
        for i, row in enumerate(methods, 3):
            start, end = (row["byteOffset"][k] for k in ("start", "end"))
            self.assertEqual(source.encode()[start:end].decode(), row["role"])
            self.assertEqual((row["file"], row["line"]), (_FILE, i))
        for hidden in ("Label", "scale", "布局", "return true", "arg"):
            self.assertNotIn(hidden, json.dumps(answer, ensure_ascii=False))

    def test_unrelated_names_and_calls_are_not_declarations(self):
        source = _source("private final int hashCode = 9; public int another() { return hashCode(); }"
                         "public boolean Equals(Object other) { return equals(other); }")
        result = _query(source)
        self.assertEqual(result["missing"], ["equals", "hashCode"])
        self.assertEqual(len(result["evidence"]), 1)

    def test_invalid_or_ambiguous_signatures(self):
        for method in (_METHOD + _METHOD.replace("Object", "java.lang.Object"), _CODE + _CODE,
                       "private int hashCode() {return 8;}", "public long hashCode() {return 0;}",
                       "public static boolean equals(Object o) {return true;}",
                       "public <Object> boolean equals(Object o) {return false;}",
                       "public boolean equals(Object[] values) {return false;}",
                       "@Override public boolean equals(Label x) {return false;}",
                       "public boolean equals(Elsewhere value) {return false;}",
                       "public boolean equals(Object... values) {return false;}"):
            with self.subTest(method=method):
                self.unknown(_query(_source(method)))

    def test_owner_scope(self):
        for source in ("import demo.Object; " + _source(_METHOD), _source("final class Nested {}"),
                       "final class Label extends View {}", "final class Label<T> {}",
                       "class Label {}", _source(_METHOD) + " class Object {}"):
            self.unknown(_query(source))

    def test_method_and_parameter_limits(self):
        methods = "".join(f"public int rate{i}() {{return 0;}}" for i in range(32))
        self.assertEqual(_query(_source(methods))["missing"], ["equals", "hashCode"])
        self.unknown(_query(_source(methods + _CODE)))
        args = ", ".join(f"int i{i}" for i in range(9))
        self.unknown(_query(_source(f"public int hashCode({args}) {{ return 1; }}")))

    def test_freeze_and_projection(self):
        inputs, labels = trial.freeze()
        self.assertEqual((trial.digest(inputs), trial.digest(labels)), (trial.INPUTS, trial.LABELS))
        self.assertEqual(trial.summary(inputs, labels)["expected"],
                         {"missing-declaration": 39, "both-declared": 9, "unknown": 42})
        expected = next(row["expected"] for row in labels if row["expected"])
        changed = deepcopy(expected)
        changed["evidence"][0]["line"] += 1
        self.assertEqual(trial.project(expected, dict(answer=changed)), "evidence-mismatch")
        self.assertEqual(trial.project(None, dict(answer=expected)), "unexpected")
        with self.assertRaises(ValueError):
            trial.score(labels, dict(inputs=trial.INPUTS, rows=[]))


if __name__ == "__main__":
    unittest.main()
