"""Go integer helpers resolved from supplied drawing files only."""
from unittest import TestCase

from jstring import Inspector, Request
from tests.test_guarded_range import ARG


DRAW = "art/draw.go"
TINT = "art/tint.go"
CALL = "emit(tint(x))"
SOURCE = "package paint\nfunc draw(x int) { " + CALL + " }\n"
HELPER = """package paint
func tint(n int) int {
    if n < 0 { return 0 }
    if n > 7 { return 7 }
    return n
}
"""
OPTIONS = dict(ARG, helpers="snapshot")


def request(source=SOURCE, selection=CALL, fact="guarded_range", options=OPTIONS):
    start = source.encode().index(selection.encode())
    return Request(DRAW, start, start + len(selection.encode()), fact, options)


class GoRangeLinks(TestCase):
    def test_only_helper_changes(self):
        view = Inspector({DRAW: SOURCE, TINT: HELPER})
        item = request()
        initial = view.decide(item)
        fact = initial.answer["facts"]["guarded_range"]
        self.assertEqual(fact["comparison"], "absent")
        self.assertEqual((fact["minimum"], fact["maximum"]), (0, 7))
        files = {DRAW: SOURCE, TINT: HELPER.replace("return 7", "return 8")}
        changed = view.updated(files).decide(item)
        self.assertEqual(changed, Inspector(files).decide(item))
        updated = changed.answer["facts"]["guarded_range"]
        self.assertEqual((updated["comparison"], updated["above"]), ("present", 23))
        self.assertEqual(view.decide(item), initial)
        self.assertEqual(view.updated({DRAW: SOURCE}).decide(item).reason.value, "unsupported")

    def test_nested_call_sites_keep_both_files(self):
        leaf = "art/ink.go"
        files = {DRAW: SOURCE, TINT: "package paint\nfunc tint(n int) int { return ink(n) }\n",
                 leaf: HELPER.replace("tint", "ink"), "other/ink.go": HELPER}
        fact = Inspector(files).decide(request()).answer["facts"]["guarded_range"]
        self.assertEqual(fact["comparison"], "absent")
        self.assertCountEqual([(c["sourceFile"], c["targetFile"]) for c in fact["calls"]],
                              [(DRAW, TINT), (TINT, leaf)])

    def test_condition_uses_linked_return_value(self):
        branch = "if tint(x) < 0 { emit(x) }"
        source = SOURCE.replace(CALL, branch)
        opts = dict(property="always-false", minParameter=-10, maxParameter=10, helpers="snapshot")
        item = request(source, branch, "condition_state", opts)
        result = Inspector({DRAW: source, TINT: HELPER}).decide(item)
        fact = result.answer["facts"]["condition_state"]
        self.assertEqual((fact["comparison"], fact["falseCount"]), ("present", 21))
        self.assertEqual([(c["sourceFile"], c["targetFile"]) for c in fact["calls"]], [(DRAW, TINT)])

    def test_unconfirmed_package_members(self):
        for extra in ({}, {"other/tint.go": HELPER}, {TINT: HELPER.replace("paint", "ink")},
                      {TINT: HELPER, "art/duplicate.go": HELPER},
                      {TINT: "//go:build linux\n\n" + HELPER},
                      {TINT: "// +build linux\n\n" + HELPER},
                      {"art/tint_linux.go": HELPER}):
            with self.subTest(extra=extra):
                result = Inspector({DRAW: SOURCE, **extra}).decide(request())
                self.assertEqual(result.reason.value, "unsupported")

    def test_local_binding_hides_package_function(self):
        source = SOURCE.replace(CALL, "tint := x; " + CALL)
        result = Inspector({DRAW: source, TINT: HELPER}).decide(request(source))
        self.assertEqual(result.reason.value, "unsupported")
