"""A conversion rule and the bits actually inserted answer different questions."""
from unittest import TestCase

from jstring import Inspector


def query(ext, text):
    first, body, last = text.split("@")
    file = "Tile." + ext
    lo, hi = len(first.encode()), len((first + body).encode())
    view = Inspector({file: first + body + last})
    result = view.at(file, lo, hi, facts="conversions,extensions")["facts"]
    assert result["extensions"]["byteOffset"] == {"start": lo, "end": hi}
    return result["extensions"]


class ExtensionTests(TestCase):
    def test_rule_and_fill_are_independent(self):
        for n, high in ((-128, "all"), (-1, "all"), (0, "none"), (127, "none")):
            result = query("java", "class T { int f() { byte x = " + str(n) + "; return @(int) x@; } }")
            self.assertEqual((result["extension"], result["highOnes"]), ("sign", high))
            self.assertEqual((result["fromBits"], result["toBits"]), (8, 32))

    def test_unsigned_source_can_have_a_high_bit_without_sign_extension(self):
        result = query("rs", "fn f() -> i128 { @255u8 as i128@ }")
        self.assertEqual(result["sourceHighBit"], "all")
        self.assertEqual((result["extension"], result["highOnes"]), ("zero", "none"))

    def test_sign_and_result_type(self):
        result = query("go", "package ui\nfunc f(n int16) uint32 { return @uint32(n)@ }")
        self.assertEqual(result["extension"], "sign")
        self.assertFalse(result["targetSigned"])
        self.assertEqual(result["preservation"], "some")
        self.assertEqual(result["highOnes"], "some")

    def test_narrowing_and_unknown_source_remain_open(self):
        for body in ("fn f(n: u16) -> u8 { @n as u8@ }", "fn f(n: i16) -> u16 { @n as u16@ }",
                     "fn f(n: usize) -> u128 { @n as u128@ }"):
            result = query("rs", body)
            self.assertFalse(result["complete"])
            self.assertNotIn("highOnes", result)
