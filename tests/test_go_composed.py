"""Same-file Go text helpers share the entry function's Boolean rows."""
import unittest

from jstring import Inspector, Reason, Request

QUESTION = {"boundary": "function", "choices": "composed-text"}
FACT = "argument_sources"
JOIN = 'func join(left string, right string) string { return left + right }'
POINT = 'frame(join(first, last))'
PAINT = """package palette
func vivid(day bool, dim bool) bool { return day && !dim }
func frame(label string) string { return join("[", label) + "]" }
%s
func paint(day bool, skip bool) string {
    if skip { return "blank" }
    first := "sk"
    var last string = "y"
    if vivid(day, false) { first = "s"; last = "ky" }
    return %s
}
""" % (JOIN, POINT)


def ask(source, point=POINT, sibling=None):
    data = source.encode()
    offset = data.rindex(point.encode())
    files = {"Paint.go": data}
    if sibling:
        files["Brush.go"] = ("package palette\n" + sibling + "\n").encode()
    request = Request("Paint.go", offset, offset + len(point.encode()), FACT, QUESTION)
    return Inspector(files).decide(request)


class GoComposed(unittest.TestCase):
    def solved(self, source, point=POINT):
        response = ask(source, point)
        self.assertEqual(response.reason, Reason.SOLVED, response.diagnostics)
        fact = response.answer["facts"][FACT]
        self.assertTrue(fact["complete"])
        self.assertLessEqual(fact["steps"], 32768)
        return fact

    def refused(self, source, point=POINT, sibling=None, reason=Reason.UNSUPPORTED):
        response = ask(source, point, sibling)
        self.assertEqual(response.reason, reason, response.diagnostics)
        fact = response.answer["facts"][FACT]
        self.assertFalse(fact["complete"] or fact["groups"] or fact["evidence"])

    def test_condition_and_nested_returns(self):
        fact = self.solved(PAINT)
        self.assertEqual((fact["groups"], fact["excluded"]), ([[0, 1]], [2, 3]))
        self.assertTrue({"helper call", "helper argument", "helper parameter", "helper return"}
                        <= {item["role"] for item in fact["evidence"]})
        changed = PAINT.replace('last = "ky"', 'last = "un"')
        self.assertEqual(self.solved(changed)["groups"], [[0], [1]])

    def test_terminal_read_and_local_helper_result(self):
        source = PAINT.replace("func paint", "func draw(label string) {}\nfunc paint")
        source = source.replace("skip bool) string", "skip bool)").replace('if skip { return "blank" }', '')
        source = source.replace("return " + POINT, "draw(" + POINT + ")")
        self.assertEqual(self.solved(source)["groups"], [[0, 1, 2, 3]])
        local = source.replace("draw(" + POINT + ")", "shade := " + POINT + "; draw(shade)")
        self.assertEqual(self.solved(local, "shade")["comparison"], "fixed")
        self.refused(source.replace("draw(label string)", "draw(label bool)"))
        self.refused(source.replace("draw(label string)", "draw(label *string)"))

    def test_scope(self):
        self.refused(PAINT.replace(JOIN, ""), sibling=JOIN)
        for other in (JOIN, "var join string", "type string = int", "const false = true"):
            with self.subTest(other=other):
                self.refused(PAINT, sibling=other)
        for imp in ('import "example.org/colour"', 'import join "fmt"', 'import . "fmt"'):
            self.refused(PAINT.replace("func vivid", imp + "\nfunc vivid"))
        self.refused(PAINT.replace("first :=", 'join := "ink"; first :='))
        self.refused(PAINT.replace("join", "fmt").replace("func vivid", 'import "fmt"\nfunc vivid'),
                     point=POINT.replace("join", "fmt"))

    def test_unsupported_helpers_even_in_short_circuit(self):
        for change in ("return join(left, right)", "return *(&left)", "return missing",
                       "return false", "tone := left; return tone"):
            with self.subTest(change=change):
                self.refused(PAINT.replace("return left + right", change))
        for change in ('false && vivid(day, dim)', 'false && vivid("sun", dim)'):
            self.refused(PAINT.replace("day && !dim", change))
        self.refused(PAINT.replace("left string", "left *string"))
        self.refused(PAINT.replace("last string", "last bool"))

    def test_depth_budget(self):
        chain = "".join(f"func tint{i}(s string) string {{ return tint{i+1}(s) }}\n"
                        for i in range(35))
        source = "package palette\n" + chain + """func tint35(s string) string { return s }
func paint() string { return tint0("sky") }
"""
        self.refused(source, 'tint0("sky")', reason=Reason.EXHAUSTED)
