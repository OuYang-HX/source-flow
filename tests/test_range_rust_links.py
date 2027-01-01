"""Explicit Rust drawing modules supplied to the integer observer."""
from unittest import TestCase

from jstring import Inspector, Request
from tests.test_guarded_range import ARG, FACT


LIB = "src/lib.rs"
HUE = "src/hue.rs"
NESTED = "src/hue/mod.rs"
CALL = "emit(hue::gain(x))"
SOURCE = "mod hue;\nfn draw(x: i32) { " + CALL + "; }\n"
ALIAS = "mod hue;\nuse hue::gain as lift;\nfn draw(x: i32) { emit(lift(x)); }\n"
HELPER = """pub fn gain(n: i32) -> i32 { return clamp(n); }
fn clamp(t: i32) -> i32 {
    if t < 0 { return 0; }
    if t > 7 { return 7; }
    return t;
}
"""


def request(path=LIB, source=SOURCE, selected=CALL, fact=FACT, options=None):
    start = source.encode().index(selected.encode())
    return Request(path, start, start + len(selected.encode()), fact,
                   options or dict(ARG, helpers="snapshot"))


class RustRangeLinks(TestCase):
    def test_qualified_export_then_private_local_call(self):
        for module in (HUE, NESTED):
            with self.subTest(module=module):
                view = Inspector({LIB: SOURCE, module: HELPER})
                fact = view.decide(request()).answer["facts"][FACT]
                self.assertEqual((fact["comparison"], fact["reached"]), ("absent", 51))
                self.assertCountEqual([(c["sourceFile"], c["targetFile"]) for c in fact["calls"]],
                                      [(LIB, module), (module, module)])

    def test_alias_and_helper_only_edit(self):
        root = "src/main.rs"
        item = request(root, ALIAS, "emit(lift(x))")
        view = Inspector({root: ALIAS, HUE: HELPER})
        changed = {root: ALIAS, HUE: HELPER.replace("return 7", "return 8")}
        self.assertEqual(view.decide(item).answer["facts"][FACT]["comparison"], "absent")
        result = view.updated(changed).decide(item)
        self.assertEqual(result, Inspector(changed).decide(item))
        fact = result.answer["facts"][FACT]
        self.assertEqual((fact["comparison"], fact["above"]), ("present", 23))

    def test_condition_uses_public_function(self):
        stmt = "if hue::gain(x) < 0 { emit(x); }"
        source = SOURCE.replace(CALL + ";", stmt)
        policy = dict(property="always-false", minParameter=-10, maxParameter=10, helpers="snapshot")
        item = request(LIB, source, stmt, "condition_state", policy)
        result = Inspector({LIB: source, HUE: HELPER}).decide(item)
        fact = result.answer["facts"]["condition_state"]
        self.assertEqual((fact["comparison"], fact["falseCount"]), ("present", 21))

    def test_missing_ambiguous_or_conditional_target(self):
        for modules in ({}, {"other/hue.rs": HELPER}, {HUE: HELPER, NESTED: HELPER},
                        {HUE: HELPER.replace("pub ", "")}, {HUE: HELPER + HELPER},
                        {HUE: "#[cfg(pastel)]\n" + HELPER},
                        {HUE: HELPER.replace("pub ", "pub(crate) ")}):
            with self.subTest(modules=modules):
                view = Inspector({LIB: SOURCE, **modules})
                self.assertEqual(view.decide(request()).reason.value, "unsupported")

    def test_unconfirmed_alias_or_module(self):
        for source in (ALIAS.replace("emit(", "let lift = x; emit("),
                       ALIAS + "fn lift(x: i32) -> i32 { return x; }",
                       ALIAS.replace("mod hue;", ""),
                       '#[path = "hue.rs"]\n' + ALIAS):
            with self.subTest(source=source):
                view = Inspector({LIB: source, HUE: HELPER})
                item = request(LIB, source, "emit(lift(x))")
                self.assertEqual(view.decide(item).reason.value, "unsupported")
