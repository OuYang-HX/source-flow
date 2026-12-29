"""Static digit and byte interpretations on inert classroom fragments."""
import json
import unittest

from evaluation.quality.number_formats import cases, run
from jstring import Inspector
from jstring.dataflow import DataFlow
from jstring.number_formats import NumberFormatContract, describe
from jstring.structure import enclosing
from jstring.typed_calls import TypedCalls


def _select(call, *, java=False, layout=None, extra=None):
    file = "sheet.java" if java else "sheet.py"
    prefix, suffix = (layout or ("// 表格\r\nclass Sheet { static int cells() { return @; } }" if java
                                 else "# 表格\r\ndef cells():\n    return @\n")).split("@")
    view = Inspector({file: prefix + call + suffix, **(extra or {})})
    ev = view.evaluator
    node = ev.exact_node(file, len(prefix.encode()), len((prefix + call).encode()))
    assert node, ev.source_error(file)
    unit = view._unit(enclosing(node), ev.language_of(file))
    return DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit), file, node, unit


class NumberFormatTests(unittest.TestCase):
    def check(self, call, fmt, value, expected, target, comparison, *, java=False):
        args = _select(call, java=java)
        _, file, node, _ = args
        before = describe(*args)
        self.assertTrue(before["complete"], before)
        self.assertEqual(before["kind"], "number-format")
        self.assertEqual(before["byteOffset"], dict(start=node.start_byte, end=node.end_byte))
        self.assertTrue(before["assumptions"])
        self.assertEqual(before["reasons"], [])
        self.assertEqual(before["format"], fmt)
        self.assertEqual(before["status"], "invalid" if value is None else "value")
        self.assertEqual("value" in before, value is not None)
        self.assertEqual(before.get("value"), None if value is None else str(value))
        self.assertFalse({"comparison", "expectedStatus", "expectedValue"} & before.keys())
        answer = describe(*args, contract=NumberFormatContract(file, node, expected))
        self.assertEqual(answer.pop("comparison"), comparison)
        self.assertEqual(answer.pop("expectedStatus"), "invalid" if target is None else "value")
        self.assertEqual("expectedValue" in answer, target is not None)
        self.assertEqual(answer.pop("expectedValue", None), None if target is None else str(target))
        self.assertEqual(before, answer)
        return answer

    def unknown(self, args, contract=None):
        result = describe(*args, contract=contract)
        self.assertFalse(result["complete"], result)
        self.assertEqual(result["status"], "unknown")
        self.assertTrue(result["reasons"])
        self.assertFalse({"value", "expectedValue"} & result.keys())
        if contract is not None:
            self.assertEqual((result["expectedStatus"], result["comparison"]), ("unknown", "unknown"))

    def test_byte_order_changes_the_sign_end(self):
        result = self.check(r"int.from_bytes(b'\x02\xff', 'little', signed=True)",
                            "little", -254, "big", 767, "different-value")
        self.assertTrue(result["signed"])
        self.check(r"int.from_bytes(b'\x02\xff', signed=False, byteorder='little')",
                   "little", 65282, "big", 767, "different-value")
        self.check(r"int.from_bytes(b'\x80\x00\x00\x00\x00\x00\x00\x00', signed=True)",
                   "big", -(2 ** 63), "little", 128, "different-value")

    def test_same_value_is_distinct_from_same_format(self):
        self.check(r"int.from_bytes(b'\xff\xff', signed=True)", "big", -1, "little", -1, "same-value")
        self.check("int.from_bytes(b'A')", "big", 65, "big", 65, "same-format")
        self.check("int('007')", 10, 7, 8, 7, "same-value")
        self.check("int('000', base=2)", 2, 0, 2, 0, "same-format")
        self.check('Integer.parseInt("-0")', 10, 0, 16, 0, "same-value", java=True)

    def test_two_language_parsers_and_decimal_assumption(self):
        self.check("int('+13')", 10, 13, 8, 11, "different-value")
        self.check("int(' -0X12 ', base=16)", 16, -18, 10, None, "invalid")
        self.check("int('0B10', 2)", 2, 2, 16, 2832, "different-value")
        self.check('Integer.parseInt("0B10", 2)', 2, None, 16, 2832, "invalid", java=True)
        self.check('java.lang.Integer.parseInt("13")', 10, 13, 8, 11, "different-value", java=True)
        self.check('Integer.parseInt("-80000001", 16)', 16, None, 10, -80000001, "invalid", java=True)
        self.check("int('Z', 36)", 36, 35, 10, None, "invalid")

    def test_invalid_never_supplies_a_fabricated_number(self):
        self.check("int('8', 8)", 8, None, 10, 8, "invalid")
        self.check("int('  ')", 10, None, 16, None, "invalid")
        self.check("int('100', 37)", None, None, 10, 100, "invalid")
        result = self.check("int.from_bytes(b'AB', 'unspecified')", None, None, "big", 16706, "invalid")
        self.assertNotIn("unspecified", json.dumps(result))
        self.check('Integer.parseInt("2", 0)', None, None, 10, 2, "invalid", java=True)

    def test_automatic_or_ambiguous_sources_and_limits(self):
        for call in ("int('010', 0)", "int('0x22', 0)", "int(text, 10)", "int('1', base=base)",
                     "int('４')", "int('1_2')", "int(b'11')", "int('1' '2')",
                     "int('" + "1" * 33 + "')", "int.from_bytes(b'123456789')",
                     "int.from_bytes(b'A', signed=flag)", "int.from_bytes(b'A', 'little', True)",
                     "int.from_bytes(b'A', order)", "int.from_bytes(b'A' + b'B')"):
            self.unknown(_select(call))
        self.unknown(_select("int('11')", extra={"other.py": "# extra\n"}))

    def test_shadowing_and_snapshot_identity(self):
        for layout in ("def int():\n    return @\n", "def grid(int):\n    return @\n",
                       "def grid(ｉｎｔ):\n    return @\n", "int = 0\n@\n", "# coding: latin-1\n@\n"):
            self.unknown(_select("int('11')", layout=layout))
        self.unknown(_select('Integer.parseInt("1")', java=True,
                             layout="class Integer { static int cells() { return @; } }"))
        args, other = _select("int('11')"), _select("int('11')")
        for value in (True, 0, 1, 37, "10", "little", 2.0, None):
            self.unknown(args, NumberFormatContract(args[1], args[2], value))
        self.unknown(args, NumberFormatContract(args[1], other[2], 10))
        self.unknown(args, NumberFormatContract("other.py", args[2], 10))
        self.unknown((other[0], *args[1:]))
        self.unknown((*args[:3], other[3]))
        self.unknown((*args[:2], args[2].child_by_field_name("function"), args[3]))

    def test_fixed_protocol(self):
        report = run("measure", list(cases()))
        self.assertEqual(report["oracleSha256"], "ddf909771054b9ee8c478a2a082d3f007bafd9f5418da7f58a8c412dcb5bff91")
        for group, count in (("value", 87), ("invalid", 21), ("unknown", 37)):
            self.assertEqual(report["scores"][group], {"calls": count, "correct": count})
        self.assertEqual(report["comparisons"]["byte-order"], {
            "correct": 99, "different-value": 28, "same-value": 15,
            "same-format": 43, "unknown": 12, "invalid": 1})
        self.assertEqual(report["comparisons"]["radix"], {
            "correct": 149, "different-value": 25, "same-value": 10,
            "same-format": 44, "unknown": 25, "invalid": 45})


if __name__ == "__main__":
    unittest.main()
