"""Static counter expressions only. No native compiler or input execution."""
from dataclasses import FrozenInstanceError, replace
import unittest

from evaluation.quality import native_updates as oracle
from jstring import Inspector
from jstring.native_updates import NativeUpdateContract, describe
from jstring.structure import enclosing


SMALL, NORMAL, WIDE = "i16-l32-ll64", "i32-l32-ll64", "i32-l64-ll64"


def _range(low, high=None):
    return dict(lower=str(low), upper=str(high if high is not None else low))


def _query(source, update, *domains, ext="c", model=NORMAL):
    file = "Count." + ext
    view = Inspector({file: source})
    ev = view.evaluator

    def locate(text):
        start = source.encode().index(text.encode())
        node = ev.exact_node(file, start, start + len(text.encode()))
        if node is None:
            raise AssertionError("expected an exact node")
        return node

    node = locate(update)
    inputs = tuple((locate(name), str(a), str(b)) for name, a, b in domains)
    args = view._ensure_flow(), file, node, view._unit(enclosing(node), ev.language_of(file))
    return args, NativeUpdateContract(file, node, model, inputs)


def _fact(*args, **kwargs):
    params, request = _query(*args, **kwargs)
    return describe(*params, contract=request)


class NativeUpdateTests(unittest.TestCase):
    def unknown(self, result):
        self.assertIs(result["complete"], False, result)
        self.assertTrue(result["reasons"])
        self.assertEqual(result["assumptions"] + result["storedIntervals"], [])
        for key in (*oracle._BOUNDS, "preservation", "arithmeticPreservation", "storagePreservation",
                    "operator", "model", "declaration", "target", "definition"):
            self.assertIsNone(result[key])

    def test_postfix_value_is_distinct_from_storage(self):
        for ext in ("c", "cpp"):
            source = "// 计数\nunsigned char tally(unsigned char count) { return count++; }"
            result = _fact(source, "count++", ("count", 255, 255), ext=ext)
            self.assertTrue(result["complete"])
            self.assertEqual(result["target"]["byteOffset"]["start"], source.encode().index(b"count++"))
            self.assertEqual(result["declaration"]["line"], 2)
            self.assertEqual(result["before"], _range(255))
            self.assertEqual(result["expressionValue"], _range(255))
            self.assertEqual(result["mathematical"], _range(256))
            self.assertEqual(result["stored"], _range(0))
            self.assertEqual((result["arithmeticPreservation"], result["storagePreservation"]), ("all", "none"))
            pre = _fact(source.replace("count++", "++count"), "++count", ("count", 255, 255), ext=ext)
            self.assertEqual(pre["expressionValue"], _range(0))

    def test_unsigned_short_promotion_changes_where_value_is_reduced(self):
        source = "void advance(unsigned short tick) { ++tick; }"
        args, spec = _query(source, "++tick", ("tick", 65535, 65535))
        narrow = describe(*args, contract=replace(spec, model=SMALL))
        wider = describe(*args, contract=spec)
        self.assertEqual((narrow["commonType"], wider["commonType"]), ("unsigned int", "int"))
        self.assertEqual((narrow["operation"], wider["operation"]), (_range(0), _range(65536)))
        for item in (narrow, wider):
            self.assertEqual(item["stored"], _range(0))
            self.assertEqual(item["preservation"], "none")

    def test_mixed_sign_and_unsigned_cancellation(self):
        source = "void advance(unsigned int tick) { tick += -1L; }"
        for model, common, stage in ((NORMAL, "unsigned long", "some"), (WIDE, "long", "all")):
            result = _fact(source, "tick += -1L", ("tick", 0, 3), model=model)
            self.assertEqual((result["commonType"], result["arithmeticPreservation"]), (common, stage))
            self.assertEqual(result["storedIntervals"], [_range(0, 2), _range(2 ** 32 - 1)])
        same = _fact(source, "tick += -1L", ("tick", 1, 8))
        self.assertEqual((same["preservation"], same["stored"]), ("all", _range(0, 7)))

    def test_split_image_after_multiple_storage_conversions(self):
        source = ("void display(int rows) { unsigned char cell=rows; const int step=2; "
                  "++cell; cell += step; }")
        result = _fact(source, "cell += step", ("rows", -4, 1))
        self.assertEqual(result["before"], _range(0, 255))
        self.assertEqual(result["storedIntervals"], [_range(0, 4), _range(255)])
        self.assertEqual(result["definition"]["byteOffset"]["start"], source.index("++cell"))
        self.assertEqual(result["preservation"], "some")

    def test_parameter_independence_and_correlated_copies(self):
        source = "void draw(unsigned char value, int count) { value = value - count; }"
        fact = _fact(source, "value = value - count", ("count", 2, 4), ("value", 1, 3))
        self.assertEqual(fact["mathematical"], _range(-3, 1))
        self.assertEqual(fact["storedIntervals"], [_range(0, 1), _range(253, 255)])
        dependent = "void draw(unsigned char value) { int other=value; value += other; }"
        self.unknown(_fact(dependent, "value += other"))
        written = dependent.replace("other=value;", "other=value; other=7;")
        self.assertEqual(_fact(written, "value += other")["mathematical"], _range(7, 262))

    def test_reject_any_signed_overflow_or_unknown_signed_store(self):
        source = "void draw(unsigned char value) { value += 2147483647; }"
        for ext in ("c", "cpp"):
            self.unknown(_fact(source, "value += 2147483647", ("value", 0, 1), ext=ext))
            self.assertEqual(_fact(source, "value += 2147483647", ("value", 0, 0), ext=ext)["stored"],
                             _range(255))
            narrow = "void draw(signed char value) { value += 1; }"
            self.unknown(_fact(narrow, "value += 1", ("value", 126, 127), ext=ext))
            earlier = "void draw(int count) { count++; unsigned char shade=2; ++shade; }"
            self.unknown(_fact(earlier, "++shade", ext=ext))
            self.unknown(_fact("int draw(unsigned value) { value++; return value; }", "value++", ext=ext))

    def test_large_literals_and_unrepresentable_decimal_magnitudes(self):
        source = "void draw(void) { unsigned long long n=18446744073709551615ULL; ++n; }"
        result = _fact(source, "++n")
        self.assertEqual(result["mathematical"], _range(2 ** 64))
        self.assertEqual(result["stored"], _range(0))
        for other in ("18446744073709551616ULL", "9223372036854775808LL", "-1U", "0xFF"):
            self.unknown(_fact(source.replace("18446744073709551615ULL", other), "++n"))

    def test_stale_contract_bad_numeric_shape_and_detached_outputs(self):
        source = "void draw(unsigned count) { count++; }"
        args, spec = _query(source, "count++", ("count", 1, 3))
        _, stale = _query(source, "count++", ("count", 1, 3))
        with self.assertRaises(FrozenInstanceError):
            spec.model = WIDE
        self.unknown(describe(*args))
        for update in (
                dict(model="host"), dict(model=None), dict(file="other.c"), dict(node=stale.node),
                dict(inputs=stale.inputs), dict(inputs=list(spec.inputs)), dict(inputs=spec.inputs * 2),
                dict(inputs=((spec.node, "1", "2"),))):
            self.unknown(describe(*args, contract=replace(spec, **update)))
        for lo, hi in (("-1", "1"), ("1", "0"), (True, "3"), ("01", "2"), ("-0", "1"), ("+1", "2"),
                       ("0", "4294967296"), ("0", "1" * 1024), ("0", 12)):
            self.unknown(describe(*args, contract=replace(spec, inputs=((spec.inputs[0][0], lo, hi),))))
        result = describe(*args, contract=spec)
        result["storedIntervals"].clear()
        result["target"]["byteOffset"].clear()
        again = describe(*args, contract=spec)
        self.assertTrue(again["target"]["byteOffset"])
        self.assertEqual(again["storedIntervals"], [_range(2, 4)])

    def test_frozen_independent_queries_and_controls(self):
        result = oracle.run("typed")
        self.assertEqual(result["inventory"]["queries"], 228)
        self.assertEqual(result["totals"]["conditional"], 156)
        self.assertEqual(result["totals"]["protected"] + result["totals"].get("syntax", 0), 72)
        self.assertEqual(result["byBasis"]["signed-arithmetic"], {"protected": 6})
        self.assertEqual(result["byBasis"]["signed-conversion"], {"protected": 16})
        _, labels = oracle.freeze()
        damaged = result["rows"][0]["answer"]
        damaged["storedIntervals"] = []
        self.assertEqual(oracle.grade(labels[0]["expected"], damaged), "invalid-evidence")
