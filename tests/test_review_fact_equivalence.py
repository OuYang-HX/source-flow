"""Regression checks for comparison of nested review facts."""
import unittest

from jstring.review import _Maps


def span(start):
    return {"start": start, "end": start + 1}


class FactEquivalenceTests(unittest.TestCase):
    def setUp(self):
        before = {"a.py": b"1 + 2\n", "b.py": b"3 + 4\n"}
        after = {"a.py": b"5\n1 + 2\n", "b.py": b"6 + 7\n3 + 4\n"}
        self.same = _Maps(before, after).equivalent_fact

    def test_nested_lists_types_and_key_sets(self):
        self.assertTrue(self.same([{}, [[]], {"x": None}], [{}, [[]], {"x": None}]))
        for a, b in (([], {}), ([], [[]]), ([1, 2], [2, 1]), ([True], [1]),
                     ({"x": False}, {"x": 0}), ({"line": 1}, {})):
            self.assertFalse(self.same(a, b))
        self.assertTrue(self.same({"value": True}, {"value": 1}))

    def test_local_positions_and_literal_values(self):
        a = {"line": 1, "byteOffset": span(0)}
        b = {"line": 2, "byteOffset": span(2)}
        self.assertTrue(self.same(a, b))
        self.assertFalse(self.same({"value": a}, {"value": b}))
        a["file"] = b["file"] = "a.py"
        self.assertTrue(self.same([a], [b]))
        self.assertFalse(self.same([a], [a]))
        self.assertFalse(self.same({"value": a}, {"value": b}))

    def test_each_argument_edge_endpoint_uses_its_own_file(self):
        edge = dict(kind="parameter-argument", callerFile="a.py", calleeFile="b.py")
        shifts = dict(calleeByteOffset=6, parameterByteOffset=6,
                      callByteOffset=2, argumentByteOffset=2)
        a = dict(edge, **{k: span(0) for k in shifts})
        b = dict(edge, **{k: span(v) for k, v in shifts.items()})
        self.assertTrue(self.same(a, b))
        for key in shifts:
            self.assertFalse(self.same(a, {**b, key: span(0)}))

    def test_first_mismatch_short_circuits_malformed_evidence(self):
        bad = {"file": "a.py", "byteOffset": {}}
        self.assertFalse(self.same([1, bad], [2, bad]))
        self.assertFalse(self.same({"x": 1, "y": bad}, {"x": 2, "y": bad}))
        with self.assertRaisesRegex(KeyError, "start"):
            self.same([bad], [bad])
