"""Portable, explicitly encoded layout labels. No target execution."""
from copy import deepcopy
from dataclasses import replace
import json
import unittest

from evaluation.quality import portable_text as trial
from jstring import Inspector
from jstring.dataflow import DataFlow
from jstring.portable_text import describe
from jstring.structure import enclosing
from jstring.typed_calls import TypedCalls
from jstring.units_of_text import TextRequirement


_DIRECT = r'sizeof(u8"Card\xC2\xA9") - 1'
_RATIO = r'sizeof(u"\xD83C\xDFC1") / sizeof(u"G"[0]) - 1'


def _select(expr, *, lang="cpp", bare=False, extra=None, prefix="", target=None):
    file = "Page." + lang
    header = "void paint() { " if bare else "static unsigned int columns(void) { return "
    source = prefix + header + expr + "; }\n"
    view = Inspector({file: source, **(extra or {})})
    ev = view.evaluator
    selection = (target or expr).encode()
    start = source.encode().index(selection)
    node = ev.exact_node(file, start, start + len(selection))
    assert node is not None, ev.source_error(file)
    flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)
    return flow, file, node, view._unit(enclosing(node), lang)


def _query(expr, required=None, **options):
    context = _select(expr, **options)
    req = None if required is None else TextRequirement(context[1], context[2], required)
    return describe(*context, requirement=req)


class PortableTextTests(unittest.TestCase):
    def unknown(self, result):
        self.assertTrue(result["reasons"])
        self.assertEqual(result, dict(kind="text-units", complete=False, status="unknown", reasons=result["reasons"],
                                      expression=None, operand=None, operation=None, basis=None, unit=None,
                                      counts=None, count=None, comparison=None))

    def test_direct_and_element_units(self):
        for lang, profile in (("c", "C23"), ("cpp", "C++23")):
            answer = _query(_DIRECT, "utf8-bytes", lang=lang)
            self.assertEqual((answer["basis"], answer["count"]), (profile + " UTF-8 code units", 6))
            self.assertEqual(answer["comparison"]["status"], "same-unit")
            self.assertIn(profile, answer["assumptions"])
            ratio = _query(_RATIO, "unicode-scalars", lang=lang)
            self.assertEqual((ratio["unit"], ratio["count"]), ("utf16-units", 2))
            self.assertEqual(ratio["counts"], {"unicode-scalars": 1, "utf8-bytes": 4, "utf16-units": 2})
            self.assertEqual(ratio["comparison"], dict(unit="unicode-scalars", count=1, sameCount=False,
                                                       sameUnit=False, status="different-count"))
            expr = r'(sizeof((u"\x6C34")) / sizeof(u"\x6C34"[0])) - 1'
            same = _query(expr, "unicode-scalars", lang=lang)
            self.assertEqual(same["comparison"]["status"], "equal-count")
            self.assertFalse(same["comparison"]["sameUnit"])

    def test_zero_and_bom_are_literal_data(self):
        for lang in ("c", "cpp"):
            counts = {"utf8-bytes": 6, "utf16-units": 4, "unicode-scalars": 4}
            for expr in (r'sizeof(u8"\xEF\xBB\xBFZ\x00T") - 1',
                         r'sizeof(u"\xFEFFZ\x0000T") / sizeof(u""[0]) - 1'):
                answer = _query(expr, lang=lang)
                self.assertEqual(answer["counts"], counts)
                self.assertIsNone(answer["comparison"])
            self.assertEqual(_query('sizeof(u8"") - 1', lang=lang)["count"], 0)

    def test_cpp_universal_names_and_builtin_types(self):
        for prefix, typ, count in (("u8", "char8_t", 5), ("u", "char16_t", 3)):
            expr = rf'sizeof({prefix}"\U0001F3C1R") / sizeof({typ}) - 1'
            self.assertEqual(_query(expr)["count"], count)
            self.unknown(_query(expr, lang="c"))
        self.unknown(_query(r'sizeof(u8"\u03B3") - 1', lang="c"))
        self.unknown(_query('sizeof(u"x") / sizeof(char16_t) - 1', lang="c"))
        self.unknown(_query('sizeof(u"x") / sizeof(char8_t) - 1'))

    def test_exact_positions_and_hidden_text(self):
        prefix = "// 标记\n"
        expr = "(" + _DIRECT.replace("sizeof(", "sizeof(\n ") + ")"
        ctx = _select(expr, prefix=prefix)
        measured = describe(*ctx)
        self.assertEqual(measured["expression"]["line"], 2)
        self.assertEqual(measured["operand"]["line"], 3)
        data = ctx[0].ev._data[ctx[1]]
        for key, snippet in (("expression", expr), ("operand", r'u8"Card\xC2\xA9"')):
            site = measured[key]
            self.assertEqual(site["file"], ctx[1])
            self.assertEqual(data[site["byteOffset"]["start"]:site["byteOffset"]["end"]], snippet.encode())
        serialized = json.dumps(measured, ensure_ascii=False)
        for token in ("Card", "标记", "columns", "return", r"\xC2", "©"):
            self.assertNotIn(token, serialized)

    def test_literal_no_implicit_operation(self):
        expr = r'u"\x03C0"'
        result = _query(expr, bare=True)
        self.assertEqual(result["counts"], {"utf8-bytes": 2, "utf16-units": 1, "unicode-scalars": 1})
        for field in ("count", "operation", "unit", "comparison"):
            self.assertIsNone(result[field])
        self.unknown(_query(expr, "utf8-bytes", bare=True))

    def test_unbound_or_partial_query(self):
        ctx = _select(_DIRECT)
        contract = TextRequirement(ctx[1], ctx[2], "utf16-units")
        for bad in ({}, replace(contract, expression=_select(_DIRECT)[2]), replace(contract, file="X.cpp"),
                    replace(contract, expression=ctx[3].node), replace(contract, unit="display-width")):
            self.unknown(describe(*ctx, requirement=bad))
        self.unknown(_query(_DIRECT, target=r'u8"Card\xC2\xA9"'))
        self.unknown(_query(_DIRECT, extra={"Other.cpp": "int extra(void){return 2;}"}))
        self.unknown(_query(_DIRECT, prefix="#define columns measure\n"))

    def test_no_guessed_encoding_or_character_width(self):
        for expr in ('sizeof(u"AB") - 1', 'sizeof(u"AB") / 2 - 1', 'sizeof(L"AB") - 1',
                     'sizeof("AB") - 1', 'sizeof(u8"非") - 1', 'sizeof(u8"AB")', 'strlen(u8"AB")',
                     'sizeof(u"AB") / sizeof(u8""[0]) - 1', 'sizeof(u8"AB") / sizeof(u8"x"[1]) - 1',
                     'sizeof(u8"AB") / sizeof(u8"xy") - 1', 'sizeof(u8"A" u8"B") - 1'):
            with self.subTest(expression=expr):
                self.unknown(_query(expr))

    def test_malformed_and_ambiguous_escapes(self):
        for body in (r"\xC0\xAF", r"\xF5\x80\x80\x80", r"\xC3", r"\xFF", r"\x1A3", r"\x2fB",
                     r"\uDE01", r"\U00110000", r"\777", r"\a"):
            self.unknown(_query(f'sizeof(u8"{body}") - 1'))
        for body in (r"\xD800Z", r"\xDBFF", r"\xDE00\xD800", r"\x01111"):
            self.unknown(_query(f'sizeof(u"{body}") / sizeof(u""[0]) - 1'))

    def test_cost_bound(self):
        self.assertEqual(_query('sizeof(u8"' + "X" * 256 + '") - 1')["count"], 256)
        self.unknown(_query('sizeof(u8"' + "X" * 257 + '") - 1'))
        self.unknown(_query(_DIRECT, prefix=" " * 16384))
        self.unknown(_query("(" * 13 + _DIRECT + ")" * 13))

    def test_protocol(self):
        inputs, labels = trial.freeze()
        self.assertEqual((trial.digest(inputs), trial.digest(labels)), (trial.INPUTS, trial.LABELS))
        summary = trial.summary(inputs, labels)
        self.assertEqual((summary["total"], summary["sources"]), (380, 194))
        original = next(row["expected"] for row in labels if row["group"] == "different-count")
        changed = deepcopy(original)
        changed["operand"]["line"] += 1
        self.assertEqual(trial.project(original, dict(answer=changed)), "evidence-mismatch")
        changed["count"] += 1
        self.assertEqual(trial.project(original, dict(answer=changed)), "wrong")
        self.assertEqual(trial.project(None, dict(answer=original)), "unexpected")
        with self.assertRaises(ValueError):
            trial.score(labels, dict(inputs=trial.INPUTS, rows=[]))


if __name__ == "__main__":
    unittest.main()
