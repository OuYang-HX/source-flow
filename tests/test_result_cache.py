"""Snapshot isolation and cost replay for Java drawing declarations."""

import unittest

from jstring.engine import Evaluator
from jstring.model import children
from jstring.result_consensus import ConsensusResults
from jstring.result_owners import ResultOwners


_FILE = "Studio.java"
_DRAWING = """class Studio {
    int shade;
    void paint() { swatch(1); }
    void trace() { swatch(2); }
    private int swatch(int ink) { return ink; }
}"""


def _snapshot(source=_DRAWING):
    ev = Evaluator({_FILE: source})
    root = ev.root_of(_FILE)
    if root.has_error:
        raise AssertionError(root)
    owner, = children(root)
    methods = [m for m in children(owner.child_by_field_name("body")) if m.type == "method_declaration"]
    return ResultOwners(ev), owner, methods


def _call(owners, method, budget=None):
    query = ConsensusResults(owners, _FILE, method)
    if budget is not None:
        query._remaining = budget
    stmt, = children(method.child_by_field_name("body"))
    node, = children(stmt)
    return query, query.classify(node)


class ResultCacheTest(unittest.TestCase):
    def test_queries_share_only_immutable_declaration_facts(self):
        owners, owner, (paint, trace, target) = _snapshot()
        first, answer = _call(owners, paint)
        second, repeated = _call(owners, trace)
        self.assertEqual(answer, ("value", (target.child_by_field_name("type"),), None))
        self.assertEqual(answer, repeated)
        self.assertEqual(first._remaining, second._remaining)
        self.assertIs(first._classes[owner], second._classes[owner])
        self.assertIs(first._signatures[target], second._signatures[target])
        fields, groups = second._classes[owner]
        self.assertIsInstance(fields, frozenset)
        self.assertIsInstance(groups[b"swatch"], tuple)
        self.assertIsInstance(second._signatures[target][1], frozenset)
        with self.assertRaises(TypeError):
            groups[b"swatch"] = ()
        before = second._remaining
        second._members(owner)
        second._signature(target)
        self.assertEqual(second._remaining, before)

    def test_changed_snapshot_has_its_own_declarations(self):
        original, owner, (paint, _, target) = _snapshot()
        first, value = _call(original, paint)
        changed = _DRAWING.replace("int swatch(int ink) { return ink; }", "void swatch(int ink) {}")
        fresh, new_owner, (new_paint, _, new_target) = _snapshot(changed)
        self.assertFalse(fresh._member_cache)
        self.assertFalse(fresh._signature_cache)
        second, result = _call(fresh, new_paint)
        self.assertEqual(value[0], "value")
        self.assertEqual(result, ("void", (new_target.child_by_field_name("type"),), None))
        self.assertIsNot(first._classes[owner], second._classes[new_owner])
        self.assertIsNot(first._signatures[target], second._signatures[new_target])

    def test_cold_and_warm_budget_boundaries(self):
        warm, _, (paint, _, _) = _snapshot()
        full, _ = _call(warm, paint)
        cost = 32768 - full._remaining
        for limit in (paint.descendant_count + 32, cost - 1, cost):
            with self.subTest(limit=limit):
                cold, _, (other, _, _) = _snapshot()
                first, a = _call(cold, other, limit)
                second, b = _call(warm, paint, limit)
                self.assertEqual(first._remaining, second._remaining)
                self.assertEqual((a[0], a[2]), (b[0], b[2]))
                if limit < cost:
                    self.assertEqual(a, ("unknown", (), "budget"))
                    self.assertFalse(cold._signature_cache)
                    if limit == paint.descendant_count + 32:
                        self.assertFalse(cold._member_cache)
                else:
                    self.assertEqual(a[0], "value")
                self.assertEqual(_call(cold, other)[1][0], "value")

    def test_failed_declarations_do_not_enter_cache(self):
        bad = _DRAWING.replace("int ink", "int... ink").replace("return ink;", "return 1;")
        owners, _, (paint, trace, _) = _snapshot(bad)
        first, a = _call(owners, paint)
        second, b = _call(owners, trace)
        self.assertEqual(a[0], "unknown")
        self.assertEqual(a, b)
        self.assertEqual(first._remaining, second._remaining)
        self.assertFalse(owners._signature_cache)
        nested = _DRAWING.replace("int shade;", "int shade; class Palette {}")
        owners, _, (paint, trace, _) = _snapshot(nested)
        for method in (paint, trace):
            self.assertEqual(_call(owners, method)[1][0], "unknown")
            self.assertFalse(owners._member_cache)
