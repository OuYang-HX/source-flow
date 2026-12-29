"""Data-model-sensitive classroom constants. Fixtures remain source text."""
import json
import unittest

from evaluation.quality.data_models import cases, run
from jstring import Inspector
from jstring.data_models import DataModelContract, describe
from jstring.dataflow import DataFlow
from jstring.structure import enclosing
from jstring.typed_calls import TypedCalls


_ALL = ("ILP32", "LP64", "LLP64")


def _select(expr, lang="c", *, layout=None, extra=None):
    file = "tiles." + lang
    before, after = (layout or "/* 方格 */\r\nint area(void) { return @; }\n").split("@")
    view = Inspector({file: before + expr + after, **(extra or {})})
    ev = view.evaluator
    node = ev.exact_node(file, len(before.encode()), len((before + expr).encode()))
    assert node, ev.source_error(file)
    unit = view._unit(enclosing(node), ev.language_of(file))
    return DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit), file, node, unit


def _contract(args, models=_ALL):
    return DataModelContract(args[1], args[2], models)


class DataModelTests(unittest.TestCase):
    def check(self, args, expected, models=_ALL):
        result = describe(*args, contract=_contract(args, models))
        self.assertTrue(result["complete"], result)
        self.assertEqual(result["kind"], "data-model-values")
        self.assertEqual(result["reasons"], [])
        self.assertTrue(result["assumptions"])
        self.assertEqual(result["byteOffset"], dict(start=args[2].start_byte, end=args[2].end_byte))
        self.assertEqual(result["comparison"], "same-value" if len(set(expected)) == 1 else "different-value")
        self.assertEqual(result["values"], [dict(model=m, value=str(v)) for m, v in zip(models, expected, strict=True)])
        self.assertNotIn("area", json.dumps(result))
        self.assertTrue(result["evidence"])
        for item in result["evidence"]:
            span = item["byteOffset"]
            node = args[0].ev.exact_node(args[1], span["start"], span["end"])
            self.assertEqual(node.type, "sizeof_expression")
        return [s["storage"] for s in result["evidence"]]

    def unknown(self, args, **kwargs):
        fact = describe(*args, **kwargs)
        self.assertFalse(fact["complete"], fact)
        self.assertEqual(fact["comparison"], "unknown")
        self.assertTrue(fact["reasons"])
        self.assertEqual(fact["values"], [])
        self.assertEqual(fact["evidence"], [])
        self.assertEqual(fact["assumptions"], [])

    def test_storage_classes_and_sizeof_result_type(self):
        for lang in ("c", "cpp"):
            self.check(_select("sizeof(unsigned char)", lang), (1, 1, 1))
            self.check(_select("sizeof(signed short int)", lang), (2, 2, 2))
            self.check(_select("sizeof(signed)", lang), (4, 4, 4))
            self.check(_select("sizeof(unsigned long long int)", lang), (8, 8, 8))
            self.assertEqual(self.check(_select("sizeof(unsigned long)", lang), (4, 8, 4)), ["long"])
            self.assertEqual(self.check(_select("sizeof(void*)", lang), (4, 8, 8)), ["void *"])
            nested = _select("sizeof(sizeof(unsigned long))", lang)
            self.assertEqual(self.check(nested, (4, 8, 8)), ["size_t"])

    def test_value_projection_not_just_variable_leaf_size(self):
        for lang in ("c", "cpp"):
            self.check(_select("sizeof(void*) / sizeof(long)", lang), (1, 1, 2))
            self.check(_select("sizeof(long) - sizeof(long)", lang), (0, 0, 0))
            self.check(_select("(sizeof(long) == sizeof(void *))", lang), (1, 1, 0))
            self.check(_select("11 / sizeof(long)", lang), (2, 1, 2))
            self.check(_select("11 % sizeof(long)", lang), (3, 3, 3))
            self.check(_select("sizeof(long) + sizeof(void*)", lang), (12, 8, 16), ("LLP64", "ILP32", "LP64"))

    def test_any_unsupported_column_prevents_a_comparison(self):
        for expr, models, expected in (
            ("sizeof(long) - sizeof(void*)", ("LP64", "ILP32"), (0, 0)),
            ("8 / (sizeof(void*) - 4)", ("LP64", "LLP64"), (2, 2)),
            ("2147483643 + sizeof(long)", ("ILP32", "LLP64"), (2147483647, 2147483647)),
        ):
            args = _select(expr)
            self.unknown(args, contract=_contract(args))
            self.check(args, expected, models)

    def test_contract_and_tree_identity(self):
        args = _select("sizeof(long)")
        self.unknown(args)
        for model in ((), ("LP64",), ("lp64", "ILP32"), ("LP64", "LP64"),
                      ("LP64", None), ("LP64", "host"), list(_ALL), _ALL + ("LP64",)):
            self.unknown(args, contract=_contract(args, model))
        other = _select("sizeof(long)")
        self.unknown(args, contract=_contract(other))
        self.unknown(args, contract=DataModelContract("other.c", args[2], _ALL))
        self.unknown(args, contract={"models": _ALL})
        self.unknown((other[0], *args[1:]), contract=_contract(args))
        self.unknown((*args[:3], other[3]), contract=_contract(args))

    def test_reject_unconfirmed_platform_and_scope(self):
        for expr in ("sizeof(double)", "sizeof(int*)", "sizeof(long[4])", "sizeof(1)",
                     "sizeof(long) / 0", "sizeof(short) % 0", "2147483647 + 1 - sizeof(int)",
                     "sizeof(int) * 0U", "sizeof(long) == sizeof(int) == 1"):
            args = _select(expr)
            self.unknown(args, contract=_contract(args))
        args = _select("sizeof(long)", extra={"more.c": "int extra(void) { return 1; }"})
        self.unknown(args, contract=_contract(args))
        for layout in ("int area(void) { return @ + 1; }", "long area(void) { return @; }",
                       "#define UNIT 4\nint area(void) { return @; }",
                       "int area(void) { /* ?? */ return @; }"):
            args = _select("sizeof(int)", layout=layout)
            self.unknown(args, contract=_contract(args))

    def test_no_truncated_evidence(self):
        expr = "sizeof(char)"
        for _ in range(4):
            expr = f"({expr}+{expr})"
        self.assertEqual(len(self.check(_select(expr), (16, 16, 16))), 16)
        args = _select(expr + " + sizeof(char)")
        self.unknown(args, contract=_contract(args))

    def test_registered_protocol(self):
        report = run("measure", list(cases()))
        self.assertEqual(report["oracleSha256"], "9fd2113cc3ad3550320a3c88308c2ce21cc18a7ca0ded46b771a2a2c8b670754")
        for group, count in (("different-value", 38), ("same-value", 24), ("unknown", 68)):
            self.assertEqual(report["scores"][group], {"correct": count, "selections": count})
        for counts in report["comparisons"].values():
            self.assertEqual(counts["correct"], 130)


if __name__ == "__main__":
    unittest.main()
