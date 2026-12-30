"""Literal payloads retain nested types and ordinary location-shaped keys."""
import unittest

from jstring.review import _Maps, review


def compare(old, new, expression):
    def source(literal):
        return f"def tint():\n    shade = {literal}\n    return {expression}\n".encode()

    head = source(new)
    start = head.rindex(expression.encode())
    span = {"start": start, "end": start + len(expression.encode())}
    capture = {"text": expression, "range": {"byteOffset": span}}
    record = dict(capture, file="palette.py", ruleId="tint", metaVariables={"single": {"X": capture}})
    report = review({"palette.py": source(old)}, {"palette.py": head}, [record],
                    captures="X", facts="value", include_values=True)
    return report["items"][0]


class ReviewLiteralTests(unittest.TestCase):
    def test_changed_nested_type_in_mapped_expression(self):
        for old, new in (1, True), (True, 1), (False, 0), (0, False):
            with self.subTest(old=old, new=new):
                item = compare(old, new, '[{"line": {"byteOffset": [shade], "file": "red"}}]')
                self.assertEqual(item["status"], "impacted")
                for side, expected in (("before", old), ("after", new)):
                    fact = item[side]["facts"]["value"]
                    self.assertTrue(fact["complete"])
                    value = fact["value"][0]["line"]["byteOffset"][0]
                    self.assertIs(type(value), type(expected))
                    self.assertEqual(value, expected)
                self.assertIn("value-changed", item["reasons"])

    def test_public_controls(self):
        self.assertEqual(compare(1, 1, "[shade]")["status"], "unchanged")
        self.assertIn("value-changed", compare(1, 2, "[shade]")["reasons"])
        self.assertIn("value-changed", compare(1, True, "shade")["reasons"])

    def test_literal_keys_are_data(self):
        same = _Maps({}, {}).equivalent_fact
        literal = {"file": "red", "line": 1, "byteOffset": {"start": 1, "end": 2},
                   "value": [None, False], "kind": "parameter-argument",
                   "callerFile": "blue", "calleeFile": "green"}
        self.assertTrue(same({"value": literal}, {"value": dict(reversed(list(literal.items())))}))
        for key, new in (("file", "green"), ("line", 2), ("byteOffset", {"start": 2, "end": 3}),
                         ("value", [None, 0])):
            self.assertFalse(same({"value": literal}, {"value": {**literal, key: new}}))

    def test_nested_types_and_scalar_contract(self):
        same = _Maps({}, {}).equivalent_fact
        self.assertTrue(same({"value": True}, {"value": 1}))
        for a, b in (([1], [True]), ([1], [1.0]), ([1], [1, 1]), ([], {}),
                     ({"a": 1}, {"b": 1}), ({"a": [1, 2]}, {"a": [2, 1]})):
            self.assertFalse(same({"value": a}, {"value": b}))
            self.assertFalse(same({"value": b}, {"value": a}))
