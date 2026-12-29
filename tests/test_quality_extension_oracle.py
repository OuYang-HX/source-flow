"""Check bit arithmetic, frozen syntax and a simulated public adapter only."""
from collections import Counter
from copy import deepcopy
import unittest

from tree_sitter import Language, Parser
import tree_sitter_go
import tree_sitter_java
import tree_sitter_rust

from evaluation.quality import extension_oracle as oracle


def reply(case, complete=None):
    if complete is None:
        complete = case.expected is not None
    result = dict(complete=complete, reasons=[] if complete else ["not established"],
                  byteOffset=dict(start=case.span[0], end=case.span[1]))
    if complete and case.expected:
        result.update(case.expected)
    return result


class ExtensionOracleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = oracle.corpus()
        cls.known = [c for c in cls.cases if c.expected]
        cls.controls = [c for c in cls.cases if c.expected is None]

    def test_frozen_denominators(self):
        self.assertEqual(oracle.digest(self.cases), oracle.FROZEN)
        self.assertEqual(len(self.cases), 459)
        self.assertEqual(len(self.known), 331)
        self.assertEqual(Counter(c.category for c in self.controls),
                         {"same-width": 43, "truncate": 73, "platform": 10, "untyped": 2})
        self.assertEqual(Counter(c.expected["extension"] for c in self.known), {"sign": 175, "zero": 156})
        self.assertEqual(Counter(c.expected["highOnes"] for c in self.known),
                         {"all": 46, "some": 41, "none": 244})
        self.assertEqual(Counter(s["effect"] for c in self.known for s in c.contracts),
                         {"same-mode": 331, "same-bits": 169, "some-different": 77, "all-different": 85})

    def test_exact_cast_nodes(self):
        modules = {"java": tree_sitter_java, "go": tree_sitter_go, "rs": tree_sitter_rust}
        kinds = {"java": "cast_expression", "go": "call_expression", "rs": "type_cast_expression"}
        parsers = {ext: Parser(Language(mod.language())) for ext, mod in modules.items()}
        for case in self.cases:
            with self.subTest(key=case.key):
                extension = case.file.split(".")[-1]
                root = parsers[extension].parse(case.source.encode()).root_node
                self.assertFalse(root.has_error)
                selected = root.descendant_for_byte_range(*case.span)
                self.assertEqual((selected.type, selected.byte_range), (kinds[extension], case.span))
                parent = selected.parent
                if extension == "go":
                    parent = parent.parent
                self.assertIn(parent.type, {"return_expression", "return_statement"})

    def test_high_bits_and_contract_witnesses_by_integer_residues(self):
        for case in self.known:
            lower, upper = map(int, case.domain)
            n, m = case.input_type.bits, case.output_type.bits
            small, wide = 2**n, 2**m
            if n == 8:
                probes = range(lower, upper + 1)
            else:
                probes = {lower, upper, *(v for v in (-1, 0, small//2-1, small//2) if lower <= v <= upper)}
            high = {(x % wide) // small for x in probes}
            full = (wide // small) - 1
            self.assertTrue(high <= {0, full})
            expected = "none" if high == {0} else "all" if high == {full} else "some"
            self.assertEqual(case.expected["highOnes"], expected)
            for contract in case.contracts:
                same = contract["equalWitness"]
                different = contract["differentWitness"]
                self.assertEqual(bool(same), contract["effect"] != "all-different")
                self.assertEqual(bool(different), contract["effect"] in {"some-different", "all-different"})
                for witness in (same, different):
                    if not witness:
                        continue
                    x = int(witness["value"])
                    self.assertTrue(lower <= x <= upper)
                    low = x % small
                    native = x % wide
                    requested = low
                    if contract["required"] == "sign" and low >= small // 2:
                        requested += wide - small
                    self.assertEqual(int(witness["actualBits"], 2), native)
                    self.assertEqual(int(witness["requiredBits"], 2), requested)
                    self.assertEqual(native != requested, witness is different)

    def test_positive_sign_extension_and_unsigned_high_bit_are_distinct(self):
        signed = [c for c in self.known if c.expected["sourceSigned"] and c.expected["highOnes"] == "none"]
        self.assertTrue(signed)
        self.assertTrue(all(c.expected["extension"] == "sign" for c in signed))
        self.assertTrue(all(c.contracts[0]["effect"] == "same-bits" for c in signed))
        unsigned = [c for c in self.known if not c.expected["sourceSigned"]]
        self.assertTrue(all(c.expected["highOnes"] == "none" for c in unsigned))
        self.assertEqual({c.contracts[1]["effect"] for c in unsigned},
                         {"same-bits", "some-different", "all-different"})

    def test_status_offsets_abstention_and_typed_fields(self):
        case = self.known[0]
        self.assertEqual(oracle.grade(case, reply(case, False)), "unknown")
        self.assertEqual(oracle.grade(case, dict(reply(case), sourceSigned=1)), "malformed")
        self.assertEqual(oracle.grade(case, dict(reply(case), fromBits=True)), "malformed")
        self.assertEqual(oracle.grade(case, dict(reply(case), reasons=["partial"])), "malformed")
        self.assertEqual(oracle.grade(case, dict(reply(case), byteOffset={})), "misaligned")
        control = self.controls[0]
        self.assertEqual(oracle.grade(control, reply(control)), "abstained")
        self.assertEqual(oracle.grade(control, dict(reply(control), extension="sign")), "partial-claim")
        self.assertEqual(oracle.grade(control, dict(reply(control, True), **case.expected)), "unexpected")

    def test_complete_simulated_packets_and_single_field_regression(self):
        catalog = {(c.file, c.source, c.span): c for c in self.cases}

        class Stub:
            def __init__(self, files):
                (self.file, self.source), = files.items()

            def at(self, file, start, end, *, facts):
                case = catalog[(file, self.source, (start, end))]
                return {"facts": {facts: reply(case)}}

        result = oracle.evaluate(Stub)
        self.assertEqual(result["totals"], {"exact": 331, "abstained": 128})
        self.assertEqual(result, oracle.score(result))
        packet = deepcopy(result)
        row = packet["records"][0]["response"]
        row["targetSigned"] = not row["targetSigned"]
        changed = oracle.score(packet)
        self.assertEqual(changed["totals"]["wrong"], 1)
        self.assertEqual(changed["fieldDifferences"], {"targetSigned": 1})
        self.assertEqual(sum(counts["unconfirmed"] for counts in changed["contracts"].values()), 2)

    def test_missing_duplicate_error_and_unstable_rows(self):
        packet = dict(sha256=oracle.FROZEN, records=[dict(key=self.cases[0].key, unstable=True),
                                                   dict(key=self.cases[1].key, error="mock")])
        self.assertEqual(oracle.score(packet)["totals"], {"missing": 457, "unstable": 1, "error": 1})
        packet["records"].append(deepcopy(packet["records"][0]))
        with self.assertRaises(ValueError):
            oracle.score(packet)


if __name__ == "__main__":
    unittest.main()
