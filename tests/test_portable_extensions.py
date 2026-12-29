"""C/C++ widening, standard header boundaries and separate display modes."""
import json
import unittest

from evaluation.quality.portable_extensions import cases, run
from jstring import Inspector
from jstring.dataflow import DataFlow
from jstring.portable_extensions import compare, describe
from jstring.structure import enclosing
from jstring.typed_calls import TypedCalls


def _select(text, lang="c", extra=None):
    file = "strip." + lang
    before, token, after = text.split("@")
    view = Inspector({file: before + token + after, **(extra or {})})
    ev = view.evaluator
    node = ev.exact_node(file, len(before.encode()), len((before + token).encode()))
    assert node, ev.source_error(file)
    unit = view._unit(enclosing(node), lang)
    return DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit), file, node, unit


_C = "#include <stdint.h>\n"
_CPP = "#include <cstdint>\n"


class PortableExtensionTests(unittest.TestCase):
    def check(self, args, mode, top, high, preservation, opposite):
        fact = describe(*args)
        self.assertTrue(fact["complete"], fact)
        self.assertEqual(fact["reasons"], [])
        self.assertTrue(fact["assumptions"])
        self.assertEqual((fact["extension"], fact["sourceHighBit"], fact["highOnes"],
                          fact["preservation"]), (mode, top, high, preservation))
        self.assertEqual(compare(fact, mode), "same-mode")
        self.assertEqual(compare(fact, "sign" if mode == "zero" else "zero"), opposite)
        self.assertEqual(compare(fact, "infer"), "unknown")
        self.assertNotIn("shade", json.dumps(fact))
        for site in fact["evidence"]:
            offset = site["byteOffset"]
            self.assertIsNotNone(args[0].ev.exact_node(args[1], offset["start"], offset["end"]))
        return fact

    def unknown(self, args):
        fact = describe(*args)
        self.assertFalse(fact["complete"], fact)
        self.assertTrue(fact["reasons"])
        self.assertFalse({"extension", "sourceHighBit", "highOnes"} & fact.keys())
        self.assertEqual(compare(fact, "zero"), "unknown")

    def test_full_range_and_value_preservation(self):
        args = _select(_C + "uint32_t shade(int8_t v) { return @(uint32_t)(v)@; }")
        fact = self.check(args, "sign", "some", "some", "some", "some-different")
        self.assertEqual((fact["fromBits"], fact["toBits"]), (8, 32))
        args = _select(_CPP + "std::int64_t shade(std::uint32_t n) { return @static_cast<std::int64_t>(n)@; }", "cpp")
        self.check(args, "zero", "some", "none", "all", "some-different")

    def test_sign_bit_need_not_set_the_added_bits(self):
        self.check(_select(_C + "int16_t shade(void) { uint8_t x = 255; return @(int16_t)x@; }"),
                   "zero", "all", "none", "all", "all-different")
        self.check(_select(_C + "uint16_t shade(void) { int8_t n = 42; return @(uint16_t)n@; }"),
                   "sign", "none", "none", "all", "same-bits")
        self.check(_select(_C + "uint64_t shade(void) { int32_t n = -2147483648; return @(uint64_t)n@; }"),
                   "sign", "all", "all", "none", "all-different")

    def test_cpp_direct_mutable_local_only(self):
        layout = _CPP + "std::uint16_t shade() { std::int8_t level = -8; return @static_cast<std::uint16_t>(level)@; }"
        self.check(_select(layout, "cpp"), "sign", "all", "all", "none", "all-different")
        self.unknown(_select(layout.replace("return", "level = 2; return"), "cpp"))
        self.unknown(_select(layout.replace("-8", "2 + 4"), "cpp"))
        self.unknown(_select(layout.replace("-8", "128"), "cpp"))
        self.unknown(_select(layout.replace("static_cast", "display"), "cpp"))

    def test_uncertain_width_binding_and_snapshot(self):
        source = _C + "int32_t shade(uint8_t v) { return @(int32_t)v@; }"
        for raw in (source.replace(_C, ""), source.replace("uint8_t", "unsigned char"),
                    source.replace("uint8_t", "uint_fast8_t"), source.replace("int32_t", "int8_t"),
                    source.replace(_C, _C + "#define UNIT 4\n"),
                    source.replace("return", "v = 1; return")):
            self.unknown(_select(raw))
        self.unknown(_select(source, extra={"also.c": "int extra(void) { return 0; }"}))
        args, other = _select(source), _select(source)
        self.unknown((other[0], *args[1:]))
        self.unknown((*args[:3], other[3]))

    def test_exhaustive_eight_bit_contracts(self):
        for row in cases():
            labels = row["labels"]
            if not labels or labels["fromBits"] != 8:
                continue
            low, high = map(int, row["domain"])
            for contract in row["contracts"]:
                agreement = set()
                for value in range(low, high + 1):
                    residue = value % 256
                    required = residue - 256 if contract["required"] == "sign" and residue >= 128 else residue
                    agreement.add((value - required) % (1 << labels["toBits"]) == 0)
                self.assertEqual(True in agreement, contract["equalWitness"] is not None)
                self.assertEqual(False in agreement, contract["differentWitness"] is not None)

    def test_frozen_protocol(self):
        report = run("measure", list(cases()))
        self.assertEqual(report["oracleSha256"], "db9bff35b35019d54d0e2ae48266f7ff67508e10f4b00e0ae25e1a98981bcd42")
        self.assertEqual(report["scores"]["total"], {"selections": 370, "exact": 244, "abstained": 126})
        for key, n in (("same-mode", 244), ("same-bits", 98), ("all-different", 98), ("some-different", 48)):
            self.assertEqual(report["effects"][key], {"correct": n})


if __name__ == "__main__":
    unittest.main()
