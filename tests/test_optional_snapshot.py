"""Return a preferred or fallback brush from a supplied sibling file."""

from unittest import TestCase

from jstring import Inspector, Request
from tests.test_optional_value_syntax import CALL, FACT, OPTIONS


SNAPSHOT = dict(OPTIONS, helpers="snapshot")


def drawings():
    yield "art/page.py", """from brush import choose
def paint():
    first = pick()
    spare = pick()
    a = choose(first, spare)
    emit(a)
""", "art/brush.py", """def choose(p, q):
    if p is None:
        return q
    return p
""", "if spare is None:\n        return\n    ", {}
    yield "art/page.go", """package art
func paint() {
    first := pick()
    spare := pick()
    a := choose(first, spare)
    emit(a)
}
""", "art/brush.go", """package art
func choose(p *int, q *int) *int {
    if p == nil { return q }
    return p
}
""", "if spare == nil { return }\n    ", {}
    yield "src/lib.rs", """mod brush;
fn paint() {
    let first: Option<i32> = pick();
    let spare: Option<i32> = pick();
    let a: Option<i32> = brush::choose(first, spare);
    emit(a);
}
""", "src/brush.rs", """pub fn choose(p: Option<i32>, q: Option<i32>) -> Option<i32> {
    if p.is_none() { return q; }
    return p;
}
""", "if spare.is_none() { return; } ", {}
    yield "art/Page.java", """package art;
class Page {
    static void paint() {
        Object first = pick();
        Object spare = pick();
        Object a = Brush.choose(first, spare);
        emit(a);
    }
}""", "art/Brush.java", """package art;
class Brush {
    static Object choose(Object p, Object q) {
        if (p == null) { return q; }
        return p;
    }
}""", "if (spare == null) { return; } ", {}
    for ext, header, null, params in (("c", "brush.h", "0", "void"), ("cpp", "brush.hpp", "nullptr", "")):
        include = f'#include "{header}"\n'
        signature = "int *choose(int *p, int *q)"
        page = include + f"""void paint({params}) {{
    int *first = pick();
    int *spare = pick();
    int *a = choose(first, spare);
    emit(a);
}}"""
        helper = include + signature + f" {{ if (p == {null}) {{ return q; }} return p; }}"
        yield ("art/page." + ext, page, "art/brush." + ext, helper,
               f"if (spare == {null}) {{ return; }} ", {"art/" + header: signature + ";\n"})
    for ext in ("js", "ts", "tsx", "ets"):
        kind, void = ("", "") if ext == "js" else (": Object | null", ": void")
        page = f"""import {{ choose }} from "./brush";
function paint(){void} {{
    let first{kind} = pick();
    let spare{kind} = pick();
    let a{kind} = choose(first, spare);
    emit(a);
}}"""
        helper = f"""export function choose(p{kind}, q{kind}){kind} {{
    if (p === null) {{ return q; }}
    return p;
}}"""
        yield "art/page." + ext, page, "art/brush." + ext, helper, "if (spare === null) { return; } ", {}


class OptionalSnapshot(TestCase):
    def check(self, path, files, expected, counts=None):
        start = files[path].encode().index(CALL.encode())
        req = Request(path, start, start + len(CALL), FACT, SNAPSHOT)
        f = Inspector(files).decide(req).answer["facts"][FACT]
        self.assertEqual(f["comparison"], expected, f.get("reasons"))
        if counts is not None:
            self.assertEqual((f["reachedCount"], f["missingCount"]), counts)

    def test_independent_and_aliased_fallbacks(self):
        for path, page, sibling, helper, guard, extra in drawings():
            before, _, after = page.rpartition("pick()")
            for case, source, expected, counts in (
                ("independent", page, "present", (4, 1)),
                ("same", before + "first" + after, "present", (2, 1)),
                ("checked", page.replace(CALL, guard + CALL), "absent", (2, 0)),
            ):
                with self.subTest(path=path, case=case):
                    self.check(path, {path: source, sibling: helper, **extra}, expected, counts)

    def test_missing_definition(self):
        for path, page, _, _, _, extra in drawings():
            with self.subTest(path=path):
                self.check(path, {path: page, **extra}, "unknown")

    def test_shadowed_import_and_wrong_arity(self):
        path, page, sibling, helper, _, _ = next(drawings())
        for replacement in ("choose = first\n    a = choose(first, spare)", "a = choose(first)"):
            with self.subTest(replacement=replacement):
                source = page.replace("a = choose(first, spare)", replacement)
                self.check(path, {path: source, sibling: helper}, "unknown")
