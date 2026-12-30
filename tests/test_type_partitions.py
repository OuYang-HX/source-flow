"""Purely static probes on small drawing predicates."""

from itertools import product
import unittest

from jstring import Inspector
from jstring.type_partitions import TypePartitionContract, describe

PY = ("bool", "int", "str", "bytes", "float", "NoneType")
ES = ("null", "undefined", "number", "string", "boolean", "bigint", "symbol")


def context(source, ext="py"):
    file = "Palette." + ext
    view = Inspector({file: source})
    fn = view.evaluator.root_of(file).named_children[-1]
    unit = view._unit(fn, view.evaluator.language_of(file))
    return view, (view._ensure_flow(), file, fn, unit)


def inspect(args, axes, accepted=None, **kwargs):
    return describe(*args, contract=TypePartitionContract(args[1], args[2], axes, accepted), **kwargs)


class TypePartitionTest(unittest.TestCase):
    def test_python_exact_identity_and_subclass(self):
        exact = context("def ink(tone):\n    return type(tone) is int\n")[1]
        member = context("def ink(tone):\n    return isinstance(tone, int)\n")[1]
        a = inspect(exact, (PY,), "110000")
        b = inspect(member, (PY,), "010000")
        self.assertEqual(a["trueBits"], "010000")
        self.assertEqual(a["acceptance"]["missingWitness"], ["bool"])
        self.assertEqual(b["trueBits"], "110000")
        self.assertEqual(b["acceptance"]["extraWitness"], ["bool"])

    def test_independent_type_product_and_position(self):
        src = (
            "# 紙と色\n"
            "def mark(left: object, right: object) -> bool:\n"
            "    return isinstance(left, (float, int)) and (type(left) is type(right) or right is None)\n"
        )
        args = context(src)[1]
        r = inspect(args, (PY, PY))
        points = list(product(PY, PY))
        self.assertEqual(r["inputs"], 36)
        allowed = {"float", "int", "bool"}

        def bits(check):
            return "".join("1" if check(x, y) else "0" for x, y in points)

        self.assertEqual(r["trueBits"], bits(lambda x, y: x in allowed and (x == y or y == "NoneType")))
        self.assertEqual(r["probes"][2]["reachedBits"], bits(lambda x, y: x in allowed and x != y))
        for p in r["probes"]:
            self.assertEqual(p["line"], 3)
            self.assertTrue(
                all(
                    (a == "1") + (b == "1") == int(c)
                    for a, b, c in zip(p["trueBits"], p["falseBits"], p["reachedBits"])
                )
            )
        pos = r["parameters"][0]["declaration"]["byteOffset"]
        self.assertEqual(src.encode()[pos["start"] : pos["end"]], b"left")

    def test_ecma_primitive_runtime_tags(self):
        for ext in ("js", "ts", "tsx", "ets"):
            with self.subTest(ext=ext):
                tags = ES[:-2] if ext == "ets" else ES
                hint = "" if ext == "js" else ": " + " | ".join(tags) if ext == "ets" else ": unknown"
                ret = "" if ext == "js" else ": boolean"
                src = (
                    f"function mark(p{hint}, q{hint}){ret} "
                    "{ return typeof p !== typeof q && (q === undefined || p === null); }"
                )
                a = context(src, ext)[1]
                r = inspect(a, (tags, tags))
                expected = "".join(
                    "1" if x != y and (y == "undefined" or x == "null") else "0"
                    for x, y in product(tags, tags)
                )
                self.assertEqual(r["trueBits"], expected)
                self.assertEqual(r["inputs"], len(tags) ** 2)
                self.assertEqual(r["trueWitness"], ["null", "undefined"])

    def test_booleans_in_values_are_not_type_probes(self):
        for source, ext, axes in (
            ("def paint(tone):\n    return tone is True\n", "py", (PY,)),
            ("def paint(tone):\n    return isinstance(tone, Ink)\n", "py", (PY,)),
            ("function paint(tone){return tone === true;}", "js", (ES,)),
            ("function paint(tone){return tone == null;}", "js", (ES,)),
            ("function paint(tone){return typeof tone === 'number' || pick(tone);}", "js", (("number",),)),
        ):
            r = inspect(context(source, ext)[1], axes)
            self.assertFalse(r["complete"])
            self.assertIsNone(r["trueBits"])
            self.assertEqual(r["probes"], [])

    def test_shadowing_at_function_or_module(self):
        for src in (
            "def float(tone):\n    return type(tone) is float\n",
            "def mix(tone, type):\n    return type(tone) is bytes\n",
            "def mix(tone):\n    return isinstance(tone, bytes)\n    bytes = str\n",
            "from palette import shade\ndef mix(tone):\n    return isinstance(tone, str)\n",
        ):
            args = context(src)[1]
            axes = (PY, PY) if "tone, type" in src else (PY,)
            self.assertFalse(inspect(args, axes)["complete"])

    def test_compatible_axes_only(self):
        args = context("function mark(color: string | null): boolean { return color !== null; }", "tsx")[1]
        self.assertEqual(inspect(args, (("null", "string"),))["trueBits"], "01")
        self.assertFalse(inspect(args, (ES,))["complete"])
        args = context("function mark(color: unknown): boolean { return color !== null; }", "ets")[1]
        self.assertFalse(inspect(args, (("null", "string"),))["complete"])

    def test_no_cross_contract_or_snapshot_state(self):
        src = "def mark(tone):\n    return type(tone) is str\n"
        _, a = context(src)
        _, b = context(src)
        before = inspect(a, (PY,))
        self.assertEqual(before["trueBits"], "001000")
        before["probes"].clear()
        self.assertEqual(inspect(a, (PY[::-1],))["trueBits"], "000100")
        self.assertTrue(inspect(a, (PY,))["probes"])
        self.assertFalse(describe(*a, contract=TypePartitionContract(b[1], b[2], (PY,)))["complete"])
        self.assertFalse(describe(*a)["complete"])

    def test_hard_limits_and_partial_results(self):
        a = context("def mark(tone):\n    return type(tone) is str or tone is None\n")[1]
        row = inspect(a, (PY,))
        self.assertEqual(row, inspect(a, (PY,), max_work=row["work"]))
        for work in (0, True, 8193, row["work"] - 1):
            result = inspect(a, (PY,), max_work=work)
            self.assertFalse(result["complete"])
            self.assertIsNone(result["acceptance"])
            self.assertEqual(result["probes"], [])
        for axis in ((), ("int", "int"), ["int"], (1,), ("float", None), ("int", "unknown")):
            self.assertFalse(inspect(a, (axis,))["complete"])
        self.assertFalse(inspect(a, (PY,), accepted="0" * 5)["complete"])

    def test_unused_axes_still_contribute(self):
        a = context("def mark(v, w, x, y):\n    return type(y) is float\n")[1]
        axes = (("int", "float", "bool", "str"),) * 4
        self.assertEqual(inspect(a, axes)["trueBits"], "0100" * 64)
        self.assertFalse(inspect(a, (PY,) + axes[1:])["complete"])


if __name__ == "__main__":
    unittest.main()
