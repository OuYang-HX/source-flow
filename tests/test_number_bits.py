"""Neutral Number examples, inspected only as text."""
from importlib.util import find_spec
import json
import unittest

from evaluation.quality import number_bits as oracle
from jstring import Inspector
from jstring.number_bits import NumberBitsContract, describe
from jstring.structure import enclosing


def _site(view, file, start, end):
    ev = view.evaluator
    node = ev.exact_node(file, start, end)
    assert node is not None, (file, start, end)
    return view._ensure_flow(), file, node, view._unit(enclosing(node), ev.language_of(file))


def _sample(marked, ext="js"):
    file = "palette." + ext
    left, expr, right = marked.split("@")
    view = Inspector({file: left + expr + right})
    return _site(view, file, len(left.encode()), len((left + expr).encode()))


def _read(expr, prefix="", ext="js", *, compare=False):
    args = _sample(f"function palette() {{ {prefix} return @{expr}@; }}", ext)
    contract = NumberBitsContract(*args[1:3]) if compare else None
    return describe(*args, contract=contract)


class NumberBitsTests(unittest.TestCase):
    def unknown(self, result):
        self.assertIs(result["complete"], False, result)
        self.assertTrue(result["reasons"])
        for field in ("comparison", "value", "storedValue", "mathValue", "domain"):
            self.assertIsNone(result[field])
        for field in ("assumptions", "evidence", "operations"):
            self.assertEqual(result[field], [])

    def test_registered_answers_and_edit_history(self):
        inventory = oracle.inventory()
        self.assertEqual(len(inventory["rows"]), 230)
        self.assertEqual(len({row["source"] for row in inventory["rows"]}), 115)
        self.assertEqual(sum(row["expected"] is not None for row in inventory["rows"]), 157)
        if find_spec("tree_sitter_arkts") is None:
            for row in inventory["rows"]:
                if row["lang"] != "arkts":
                    view = Inspector({row["file"]: row["source"]})
                    answer = oracle._query(view, row, False)
                    required = oracle._query(view, row, False, contract=True)
                    self.assertEqual(oracle.classify(row, answer, required),
                                     "exact" if row["expected"] else "protected", row["key"])
            return
        run = oracle.measure()
        self.assertEqual(run["grades"], {"exact": 157, "protected": 73})
        self.assertEqual(run["detail"], {"preserved": 112, "changed": 24, "unknown": 21})
        self.assertEqual(run["historyGrades"], {"exact": 12, "protected": 4})
        self.assertEqual((run["unchanged"], run["equivalent"]), (16, 12))

    def test_digits_at_signed_boundaries(self):
        numbers = (-4294967297, -2147483648, -1.25, 0, 1, 2147483647, 4294967296, 9007199254740991)
        for i, a in enumerate(numbers):
            for op in ("&", "|", "^", "<<", ">>", ">>>", "~"):
                inputs = (a,) if op == "~" else (a, numbers[(i + 3) % len(numbers)])
                expr = "~" + str(a) if op == "~" else (" " + op + " ").join(map(str, inputs))
                with self.subTest(expr=expr):
                    fact = _read(expr)
                    expected = oracle._bits(expr, op, *inputs)
                    self.assertTrue(fact["complete"], fact)
                    self.assertEqual(fact["value"], expected.pop("value"))
                    expected.pop("text")
                    self.assertEqual({k: fact["operations"][0][k] for k in expected}, expected)
                    self.assertIsNone(fact["comparison"])

    def test_exact_literal_and_unavailable_reference(self):
        for expr, answer in (("-0.5 & 255", 0), ("7.5e-1 | 2", 2), ("1 << 128", 1),
                             ("-99 >>> 32", 4294967197), ("(3 << 127) << 75", 0)):
            with self.subTest(expr=expr):
                fact = _read(expr, compare=True)
                self.assertEqual(fact["value"], answer)
                self.assertEqual(fact["comparison"]["effect"], "unknown")
                self.assertIsNone(fact["mathValue"])
        fact = _read("(1 << 40) + 1", compare=True)
        self.assertEqual((fact["value"], fact["mathValue"]), (257, str(2**40 + 1)))
        self.assertEqual(fact["comparison"]["effect"], "changed")
        # The selection compares a final value. Losing bits earlier can be immaterial.
        self.assertEqual(_read("(1 << 40) & 3", compare=True)["comparison"]["effect"], "preserved")

    def test_writes_replacements_and_selected_subexpressions(self):
        prefix = "let col; col = 1; col <<= 3; "
        for expr, result, stored in (("++col", 9, 9), ("--col", 7, 7), ("col--", 8, 7), ("col++", 8, 9),
                                     ("(col += 2)", 10, 10), ("col *= 4", 32, 32), ("col -= 5", 3, 3)):
            fact = _read(expr, prefix)
            self.assertEqual((fact["value"], fact["storedValue"]), (result, stored), expr)
        saved = _read("saved", prefix + "const saved = col++; col ^= 2;")
        self.assertEqual(saved["value"], 8)
        self.assertEqual([op["operator"] for op in saved["operations"]], ["<<="])
        self.unknown(_read("col", prefix + "col = 9;"))
        fact = describe(*_sample("let col = 1 << 3; col ^= @col@;"))
        self.assertEqual(fact["value"], 8)
        fact = describe(*_sample("let col = 1 << 3; col ^= 2; @col@ | 4;"))
        self.assertEqual(fact["value"], 10)
        fact = describe(*_sample("const hues = () => { const col = 5; return (@col | 3@) + 1; };"))
        self.assertEqual(fact["value"], 7)
        fact = describe(*_sample("const shade = 99; function dim(){const shade = 2; return @shade ^ 1@;}"))
        self.assertEqual(fact["value"], 3)

    def test_unconfirmed_operands_and_effects(self):
        for expr in ("0.3 ^ 3", "1e-25 | 4", "1e500 & 3", "1 << 1n", "1n | 0n", "'4' | 1", "true << 1",
                     "unknown | 1", "NaN ^ 3", "Infinity >> 2", "number() ^ 0", "((-2) * 0) << 3",
                     "9007199254740992 | 0", "012 | 2", "1 / 2 | 1", "0.5 + 0.5 | 0", "4 * 5"):
            with self.subTest(expr=expr):
                self.unknown(_read(expr, compare=True))
        for head, expr in (("let x = 1;", "(x = 8) << 2"), ("let x = 1;", "x++ & 1"),
                           ("let x = 1;", "x |= ++x"), ("let x = 1; x ||= 4;", "x | 1"),
                           ("let x = 2; draw();", "x | 2"), ("let x = (x = 4|1);", "x"),
                           ("let x;", "x |= 3"), ("const x = 4;", "x <<= 2"),
                           ("let [x] = [6];", "x & 2"), ("let x = 1; if (x) x++;", "x << 2"),
                           ("const x = 2; const x = 4;", "x | 1"), ("return 3;", "7 | 4"),
                           ("const xs = [3];", "xs[0] ^ 2"), ("var x = 2;", "x >> 1")):
            with self.subTest(prefix=head, expr=expr):
                self.unknown(_read(expr, head))
        self.unknown(_read("col << 2", "const col: any = 3;", "ts"))
        self.unknown(describe(*_sample("function f(c: number){return @c << 2@;}", "tsx")))
        _, file, node, unit = _sample("function f(){return @2 << 2@; const x = 1;}")
        malformed = Inspector({file: "function f(){return 2 << 2; const x = ;}"})
        self.assertTrue(malformed.evaluator.source_error(file))
        self.unknown(describe(malformed._ensure_flow(), file, node, unit))
        self.unknown(describe(*_sample("def scale(): return @2 << 2@\n", "py")))

    def test_contract_scope_privacy_and_detached_results(self):
        code = "function secretChart(){let secretSwatch = 2; return @secretSwatch << 33@;}"
        args = _sample(code)
        again = _sample(code)
        original = describe(*args)
        self.assertTrue(original["complete"])
        self.assertNotIn("secret", json.dumps(original))
        self.assertIsNone(original["comparison"])
        self.assertEqual(describe(*args, contract=NumberBitsContract(*args[1:3]))["comparison"]["effect"], "changed")
        for bad in (NumberBitsContract(*again[1:3]), NumberBitsContract("other.js", args[2]),
                    NumberBitsContract(*args[1:3], "truncate"), {"required": "mathematical-integer"}):
            self.unknown(describe(*args, contract=bad))
        self.unknown(describe(args[0], args[1], again[2], args[3]))
        original["operations"][0]["operands"][0]["converted"] = 5
        original["evidence"][0]["byteOffset"].clear()
        original["domain"].clear()
        self.assertEqual(describe(*args), describe(*again))

    def test_early_errors_and_restricted_environments(self):
        for key in ("let", "arguments", "eval", "private"):
            with self.subTest(name=key):
                self.unknown(_read(f"{key} | 1", f"let {key} = 5;"))
        self.unknown(describe(*_sample("function sweep(){return @2 << 4@; const ink;}")))
        self.unknown(describe(*_sample("function sweep(await){return @3 << 1@;}")))
        self.unknown(describe(*_sample("let NaN = 2; @NaN ^ 2@;")))
        # Shadowing an ordinary global property inside an isolated function is well defined.
        self.assertEqual(_read("NaN ^ 3", "let NaN = 2;")["value"], 1)

    def test_budget_and_eviction(self):
        self.assertEqual(_read("~" * 16 + "2")["value"], 2)
        self.unknown(_read("~" * 17 + "2"))
        self.unknown(_read("(" * 26 + "2 << 1" + ")" * 26))
        self.unknown(_read("2 << 1", "1;" * 128))
        self.unknown(_read("2 << 1", "/*" + " " * 262144 + "*/"))
        self.unknown(_read("x", "let x = 1 | 1; " + "x++;" * 28))
        file = "colors.js"
        code = "".join(f"function f{i}() {{ return {i} | 1; }}\n" for i in range(68))
        view = Inspector({file: code})
        for i in [*range(68), 0]:
            expr = f"{i} | 1"
            start = code.index("return " + expr) + len("return ")
            args = _site(view, file, start, start + len(expr))
            self.assertEqual(describe(*args)["value"], i | 1)
        cache = view._ensure_flow()._number_bits_cache
        self.assertLessEqual(len(cache.entries), 64)
        self.assertLessEqual(cache.size, 4096)


if __name__ == "__main__":
    unittest.main()
