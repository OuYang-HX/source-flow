"""Paper-number place value facts on closed scalar signatures."""
import json
import unittest

from evaluation.quality import byte_order as protocol
from jstring.byte_order import ByteOrderContract, describe
from jstring.direct_calls import parameters
from jstring.inspection import Inspector
from jstring.structure import units


def _context(extension, source, expression):
    file = "Chart." + extension
    view = Inspector({file: source})
    ev = view.evaluator
    fn = next(units(ev.root_of(file)))
    language = ev.language_of(file)
    before = source[:source.rindex(expression)]
    a = len(before.encode())
    node = ev.exact_node(file, a, a + len(expression.encode()))
    return (view._ensure_flow(), file, node, view._unit(fn, language)), parameters(fn, language)


def _ask(ext, head, expr, tail="; }", *, order=(0, 1), required="little"):
    args, slots = _context(ext, head + expr + tail, expr)
    channel_order = tuple(slots[i] for i in order)
    return describe(*args, contract=ByteOrderContract(args[1], args[2], channel_order, required))


_PY = "def paper(a:int, b:int)->int:\n    return "
_JAVA = "class Chart { static int paper(int a, int b) { return "
_GO = "package studio\nfunc paper(a,b byte) uint32 { return "
_RUST = "fn paper(a:u8, b:u8)->u32 { "


class ByteOrderTest(unittest.TestCase):
    def assertUnknown(self, row):
        self.assertFalse(row["complete"])
        self.assertEqual((row["status"], row["comparison"]), ("unknown", "unknown"))
        self.assertTrue(row["reasons"])
        self.assertEqual(row["bitSources"], [])
        self.assertEqual(row["slots"], [])
        self.assertEqual(row["channels"], [])
        self.assertIsNone(row["witness"])

    def test_registration(self):
        data = protocol.register()
        self.assertEqual(data["inventory"]["cases"], 273)
        self.assertEqual(data["inventory"]["comparisons"], dict(equivalent=102, different=91, unknown=80))
        subset = [q for q in data["queries"] if q["id"].split("/")[1] in ("four", "off-grid", "overlap")]
        sample = dict(data, queries=subset)
        first = protocol.replay(sample, "typed")
        self.assertEqual(first["counts"], dict(equivalentExact=9, differentExact=9, unknownExact=9))
        self.assertEqual(first, protocol.replay(sample, "typed", reverse=True))

    def test_contract_identity_and_precise_selector(self):
        expr = "a | (b << 8)"
        args, (a, b) = _context("py", _PY + expr, expr)
        old, stale = _context("py", _PY + expr, expr)
        file, node = args[1:3]
        self.assertUnknown(describe(*args))
        for bad in [
            ByteOrderContract("Other.py", node, (a, b), "little"),
            ByteOrderContract(file, old[2], (a, b), "little"),
            ByteOrderContract(file, node, stale, "little"),
            ByteOrderContract(file, node, (a, a), "little"),
            ByteOrderContract(file, node, (a, node.child_by_field_name("left")), "little"),
            ByteOrderContract(file, node, (a,), "little"),
            ByteOrderContract(file, node, [a, b], "little"),
            ByteOrderContract(file, node, (a, b), "automatic"),
        ]:
            self.assertUnknown(describe(*args, contract=bad))
        inner = node.child_by_field_name("right")
        self.assertUnknown(describe(*args[:2], inner, args[3], contract=ByteOrderContract(file, inner, (a, b), "little")))
        contract = ByteOrderContract(file, node, (a, b), "little")
        self.assertUnknown(describe(old[0], *args[1:], contract=contract))
        self.assertUnknown(describe(*args[:3], old[3], contract=contract))

    def test_external_order_changes_without_reparsing(self):
        expr = "b | (a << 8)"
        args, slots = _context("py", "# 纸\n" + _PY + expr, expr)
        def query(channels, required):
            return describe(*args, contract=ByteOrderContract(args[1], args[2], channels, required))

        wrong = query(slots, "little")
        self.assertEqual(wrong["comparison"], "different")
        self.assertEqual(wrong["witness"], dict(inputs=[1, 0], expected=1, actual=256))
        wrong["channels"][0]["weights"].clear()
        self.assertEqual(query(slots, "big")["channels"][0]["weights"], [256])
        other = query(slots[::-1], "little")
        self.assertEqual(other["order"], "little")
        self.assertEqual(other["bitSources"][:16], [1 << i for i in range(16)])
        self.assertIsNone(other["witness"])
        self.assertNotIn("paper", json.dumps(other))

    def test_distinguish_reads_repetition_and_merged_origins(self):
        same = _ask("py", _PY, "(b << 8) | a | a", "")
        self.assertEqual(same["comparison"], "equivalent")
        self.assertEqual(len(same["channels"][0]["reads"]), 2)
        self.assertEqual(same["repeatedChannels"], [])
        duplicated = _ask("py", _PY, "(a << 8) | a", "")
        self.assertEqual(duplicated["repeatedChannels"], [0])
        self.assertEqual(duplicated["missingChannels"], [1])
        self.assertEqual(duplicated["channels"][0]["weights"], [1, 256])
        merged = _ask("py", _PY, "b | a", "")
        self.assertEqual(merged["emptySlots"], [1])
        self.assertEqual(merged["slots"][0]["channels"], [0, 1])
        self.assertEqual(merged["bitSources"][0], 257)

    def test_disjoint_addition(self):
        self.assertUnknown(_ask("py", _PY, "a + (b << 7)", ""))
        row = _ask("py", _PY, "(a & 15) + (b & 240)", "")
        self.assertEqual(row["comparison"], "different")
        self.assertEqual(row["witness"], dict(inputs=[16, 0], expected=16, actual=0))
        self.assertEqual(_ask("py", _PY, "256 * b + a", "")["order"], "little")

    def test_java_sign_and_narrowing(self):
        copied = _ask("java", _JAVA, "((byte)b << 8) | a", "; }}")
        self.assertEqual(copied["order"], "little")
        self.assertEqual(copied["comparison"], "different")
        self.assertTrue(copied["mayBeNegative"])
        self.assertEqual(copied["signCopyBits"], list(range(16, 32)))
        self.assertEqual(copied["witness"], dict(inputs=[0, 128], expected=32768, actual=-32768))
        cleaned = _ask("java", _JAVA, "(((byte)b & 255) << 8) | a", "; }}")
        self.assertEqual(cleaned["comparison"], "equivalent")
        self.assertEqual(cleaned["signCopyBits"], [])
        self.assertUnknown(_ask("java", _JAVA.replace("int a", "byte a"), "a | (b << 8)", "; }}"))
        large = _ask("java", _JAVA.replace("int paper", "long paper"), "a | ((long)b << 63)", "; }}")
        self.assertEqual(large["witness"]["actual"], str(-(1 << 63)))

    def test_go_cast_order_and_shadow(self):
        first = _ask("go", _GO, "uint32(a) | (uint32(b) << 8)", " }")
        late = _ask("go", _GO, "uint32(a) | uint32(b << 8)", " }")
        self.assertEqual(first["comparison"], "equivalent")
        self.assertEqual(late["missingChannels"], [1])
        self.assertTrue(late["channels"][1]["reads"])
        self.assertUnknown(_ask("go", _GO.replace("a,b", "uint32,b"), "uint32(b) | uint32", " }"))

    def test_rust_shift_syntax_and_range(self):
        self.assertUnknown(_ask("rs", _RUST, "(a as u32) | (b as u32 << 8)", " }"))
        self.assertUnknown(_ask("rs", _RUST, "(a as u32) | ((b << 8) as u32)", " }"))
        self.assertEqual(_ask("rs", _RUST, "(a as u32) | ((b as u32) << 8)", " }")["order"], "little")
        word = _ask("rs", _RUST, "((a as i8) as u32) | ((b as u32) << 8)", " }")
        self.assertEqual(word["witness"], dict(inputs=[128, 0], expected=128, actual=4294967168))
        self.assertFalse(word["mayBeNegative"])
        self.assertTrue(word["signCopyBits"])

    def test_abi_independent_operators(self):
        for ext in ("c", "cpp"):
            for t in ("int", "unsigned char"):
                self.assertUnknown(_ask(ext, f"unsigned long paper({t} a,{t} b){{return ", "a | (b << 8)"))
            head = "unsigned long paper(unsigned long a,unsigned long b){return "
            exact = _ask(ext, head, "a | (b << 8)")
            self.assertEqual(exact["result"], dict(bits=32, signed=False, widthKind="minimum"))
            self.assertUnknown(_ask(ext, head, "a | (b << 32)"))
            self.assertUnknown(_ask(ext, "#define TONE 1\n" + head, "a | (b << 8)"))

    def test_width_specific_shift_counts(self):
        masked = _ask("java", _JAVA, "a | (b << 32)", "; }}")
        self.assertEqual(masked["bitSources"][0], 257)
        self.assertEqual(masked["emptySlots"], [1])
        for ext in ("ts", "tsx", "ets"):
            head = "function paper(a:number,b:number):number { return "
            self.assertEqual(_ask(ext, head, "a | (b << 32)")["bitSources"][0], 257)
            self.assertTrue(_ask(ext, head, "a | (b << 24)")["mayBeNegative"])
            self.assertFalse(_ask(ext, head, "(a | (b << 24)) >>> 0")["mayBeNegative"])

    def test_unsupported_boundaries(self):
        for expr in ("a | (b << 99)", "a | (b << -1)", "a | extra", "a + b", "paper(a,b)", "a * 255 + b",
                     "a ^ (b << 8)", "a | (b << a)", "a if b else 0", "(" * 30 + "a | b" + ")" * 30):
            self.assertUnknown(_ask("py", _PY, expr, ""))
        self.assertUnknown(_ask("py", "# coding: utf-16\n" + _PY, "a | (b << 8)", ""))
        self.assertEqual(_ask("py", "# coding: utf-8\n" + _PY, "a | (b << 8)", "")["order"], "little")


if __name__ == "__main__":
    unittest.main()
