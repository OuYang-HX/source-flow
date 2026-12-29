"""Demand-only indexes and evidence isolation across snapshots."""
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector
from jstring import go_integers, units_of_text


def _at(view, expression, fact="shift_operands", fname="page.go"):
    data = view.evaluator.root_of(fname).text
    start = data.index(expression.encode())
    return view.at(fname, start, start+len(expression.encode()), facts=fact)["facts"][fact]


class LexicalCacheTests(TestCase):
    def test_successful_go_index_is_private_bounded_and_snapshot_local(self):
        lines = [f"func size{i}(r Pixels) Pixels {{ r <<= {10+i}; r >>= {20+i}; return r }}" for i in range(10)]
        files = {"page.go": "package screen\n" + "\n".join(lines),
                 "type.go": "package screen\ntype Pixels uint8\n"}
        view = Inspector(files)
        first = _at(view, "r <<= 10")
        self.assertEqual(first["atLeastWidth"], "all")
        first["evidence"].clear()
        cache = view._dataflow.go_integer_indexes
        self.assertEqual(len(cache), 1)
        with patch.object(go_integers._Integers, "_build", side_effect=AssertionError("unexpected rebuild")):
            self.assertEqual(_at(view, "r >>= 20")["atLeastWidth"], "all")
        self.assertTrue(_at(view, "r <<= 10")["evidence"])
        for i in range(1, 10):
            self.assertTrue(_at(view, f"r <<= {10+i}")["complete"])
        self.assertEqual(len(cache), 8)
        changed = dict(files, **{"type.go": "package screen\ntype Pixels int32\n"})
        nxt = view.updated(changed)
        self.assertEqual(_at(nxt, "r <<= 10")["atLeastWidth"], "none")
        self.assertIsNot(nxt._dataflow.go_integer_indexes, cache)
        self.assertEqual(_at(view, "r <<= 10")["atLeastWidth"], "all")
        self.assertEqual(_at(nxt, "r <<= 10"), _at(Inspector(changed), "r <<= 10"))

    def test_index_failure_is_not_a_valid_table(self):
        code = "package screen\nfunc size(r X) X { r <<= 10;return r }"
        view = Inspector({"page.go":code, "other.go":"package different\ntype X int8"})
        self.assertFalse(_at(view, "r <<= 10")["complete"])
        self.assertFalse(view._dataflow.go_integer_indexes)

    def test_primitive_fast_path_and_refinement_agree_in_both_orders(self):
        files = {"page.go": "package screen\nfunc size(x int8) int8 {return x << 3}"}
        a, b = Inspector(files), Inspector(files)
        basic = _at(a, "x << 3", "shifts")
        self.assertTrue(basic["complete"])
        self.assertEqual(_at(b, "x << 3"), basic)
        self.assertEqual(_at(a, "x << 3"), basic)
        self.assertNotIn("go_integer_indexes", vars(a._dataflow))
        self.assertNotIn("go_integer_indexes", vars(b._dataflow))

    def test_different_contracts_share_only_the_detached_measurement(self):
        file, expr = "text.py", 'len("𠮷a")'
        view = Inspector({file: expr})
        def request(unit):
            return view.measure_text(file, 0, len(expr.encode()), required_unit=unit)["facts"]["text_units"]
        first = request("utf8-bytes")
        self.assertEqual(first["comparison"]["count"], 5)
        first["counts"].clear()
        with patch.object(units_of_text, "_text", side_effect=AssertionError("duplicate literal work")):
            self.assertEqual(request("utf16-units")["comparison"]["count"], 3)
            self.assertEqual(request("unicode-scalars")["comparison"]["status"], "same-unit")
            self.assertFalse(request("invalid")["complete"])
            self.assertIsNone(_at(view, expr, "text_units", file)["comparison"])

    def test_encoding_validation_is_once_per_source_snapshot(self):
        file = "captions.py"
        samples = ['"map"', '"pane"', '"🎈"']
        source = "# " + "a"*320000 + "\n" + "\n".join(samples)
        view = Inspector({file: source})
        with patch.object(units_of_text, "_header", wraps=units_of_text._header) as read:
            for sample in samples:
                self.assertTrue(_at(view, sample, "text_units", file)["complete"])
            self.assertEqual(read.call_count, 1)
            new = view.updated({file: "# coding: latin-1\n"+source})
            self.assertFalse(_at(new, samples[0], "text_units", file)["complete"])
            self.assertEqual(read.call_count, 2)
