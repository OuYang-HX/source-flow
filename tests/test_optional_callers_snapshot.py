"""Trace a guarded brush observation back to two picks in a sibling caller."""

from unittest import TestCase

from jstring import Inspector, Request
from tests.test_optional_value_syntax import FACT, OPTIONS


SNAPSHOT = dict(OPTIONS, callers="snapshot")
CALL = "emit(p)"


def drawings():
    yield "art/page.py", """from brush import paint
def draw():
    a = pick()
    b = pick()
    paint(a,b)
""", "art/brush.py", """def paint(p, q):
    if q is None:
        return
    emit(p)
""", {}
    yield "art/page.go", """package art
func draw() {
    a := pick()
    b := pick()
    paint(a,b)
}
""", "art/brush.go", """package art
func paint(p *int, q *int) {
    if q == nil { return }
    emit(p)
}
""", {}
    yield "src/lib.rs", """mod brush;
fn draw() {
    let a: Option<i32> = pick();
    let b: Option<i32> = pick();
    brush::paint(a,b);
}
""", "src/brush.rs", """pub fn paint(p: Option<i32>, q: Option<i32>) {
    if q.is_none() { return; }
    emit(p);
}
""", {}
    yield "art/Page.java", """package art;
class Page {
    static void draw() {
        Object a = pick();
        Object b = pick();
        Brush.paint(a,b);
    }
}""", "art/Brush.java", """package art;
class Brush {
    static void paint(Object p, Object q) {
        if (q == null) { return; }
        emit(p);
    }
}""", {}
    for ext, header, params, null in (("c", "brush.h", "void", "0"), ("cpp", "brush.hpp", "", "nullptr")):
        include = f'#include "{header}"\n'
        signature = "void paint(int *p, int *q)"
        page = include + f"""void draw({params}) {{
    int *a = pick();
    int *b = pick();
    paint(a,b);
}}"""
        brush = include + signature + f" {{ if (q == {null}) {{ return; }} emit(p); }}"
        yield "art/page." + ext, page, "art/brush." + ext, brush, {"art/" + header: signature + ";\n"}
    for ext in ("js", "ts", "tsx", "ets"):
        kind, void = ("", "") if ext == "js" else (": Object | null", ": void")
        page = f"""import {{ paint }} from "./brush";
function draw(){void} {{
    let a{kind} = pick();
    let b{kind} = pick();
    paint(a,b);
}}"""
        brush = f"""export function paint(p{kind}, q{kind}){void} {{
    if (q === null) {{ return; }}
    emit(p);
}}"""
        yield "art/page." + ext, page, "art/brush." + ext, brush, {}


def observe(files, path):
    start = files[path].encode().index(CALL.encode())
    req = Request(path, start, start + len(CALL), FACT, SNAPSHOT)
    return Inspector(files).decide(req).answer["facts"][FACT]


class OptionalCallersSnapshot(TestCase):
    def test_second_parameter_guard_checks_first_only_for_shared_pick(self):
        for caller, page, target, brush, extra in drawings():
            for args, expected, missing in (("a,b", "present", 1), ("b,a", "present", 1),
                                            ("a,a", "absent", 0)):
                with self.subTest(caller=caller, args=args):
                    source = page.replace("paint(a,b)", f"paint({args})")
                    files = {caller: source, target: brush, **extra}
                    fact = observe(files, target)
                    self.assertEqual(fact["comparison"], expected, fact.get("reasons"))
                    self.assertEqual((fact["reachedCount"], fact["missingCount"]), (2, missing))

    def test_unbound_brush_parameters_without_caller(self):
        for _, _, target, brush, extra in drawings():
            with self.subTest(target=target):
                self.assertEqual(observe({target: brush, **extra}, target)["comparison"], "unknown")
