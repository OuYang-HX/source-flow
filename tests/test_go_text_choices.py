"""Go local text partitions for small drawing helpers."""
import json
import unittest

from jstring import Inspector, Reason
from tests.test_text_choices import case, part


PAINT = """package palette
func paint(day bool, wide bool, skip bool) string {
    if skip { return "blank" }
    var hue string
    if day && !wide { hue = "青" } else { hue = "墨" }
    copyHue := hue
    tone := copyHue + "色"
    return tone
}
"""
DRAW = """package palette
func draw(label string) string { return label }
func paint(day bool) {
    tone := "sky"
    if day { tone = "sun" }
    draw(tone)
}
"""


def decide(src, sibling=None):
    inspector, request = case(src, "go")
    if sibling:
        inspector = Inspector({"Paint.go": src.encode(), "Other.go": sibling.encode()})
    return inspector.decide(request)


class GoTextChoices(unittest.TestCase):
    def solved(self, src):
        response = decide(src)
        self.assertEqual(response.reason, Reason.SOLVED, response.diagnostics)
        fact = part(response)
        self.assertTrue(fact["complete"] and fact["evidence"])
        self.assertLessEqual(fact["steps"], 32768)
        return fact

    def refused(self, src, reason=Reason.UNSUPPORTED, sibling=None):
        response = decide(src, sibling)
        self.assertEqual(response.reason, reason, response.diagnostics)
        fact = part(response)
        self.assertEqual(fact["comparison"], "unknown")
        self.assertFalse(fact["complete"] or fact["groups"] or fact["parameters"]
                         or fact["excluded"] or fact["evidence"])

    def test_typed_local_copy_and_reach(self):
        fact = self.solved(PAINT)
        self.assertEqual(fact["groups"], [[0, 2, 3], [1]])
        self.assertEqual(fact["excluded"], [4, 5, 6, 7])
        self.assertEqual([(p["changesValue"], p["changesReach"]) for p in fact["parameters"]],
                         [(True, False), (True, False), (False, True)])
        self.assertNotIn("墨", json.dumps(fact, ensure_ascii=False))

    def test_correlated_fragments(self):
        fact = self.solved("""package palette
func paint(day bool) string {
    prefix := "sk"
    suffix := "y"
    if day { prefix = "s"; suffix = "ky" }
    tone := prefix + suffix
    return tone
}
""")
        self.assertEqual((fact["comparison"], fact["groups"]), ("fixed", [[0, 1]]))

    def test_only_proven_sole_direct_argument(self):
        self.assertEqual(self.solved(DRAW)["groups"], [[0], [1]])
        for stmt in ("other(tone)", "draw(draw(tone))", "draw(tone, tone)", "f := draw; f(tone)",
                     "draw(tone); draw(tone)", "defer draw(tone)", "draw(tone); return"):
            with self.subTest(stmt=stmt):
                self.refused(DRAW.replace("draw(tone)", stmt))

    def test_index_limits_are_independent_of_final_read_shape(self):
        for source in (PAINT, DRAW):
            view, req = case(source, "go")
            view._ensure_flow().resolver._max_nodes = 1
            for attempt in range(2):
                with self.subTest(source=source, attempt=attempt):
                    answer = view.decide(req)
                    self.assertEqual(answer.reason, Reason.EXHAUSTED)
                    self.assertEqual(part(answer)["comparison"], "unknown")

    def test_primitive_scope(self):
        for decl in ("type bool = int", "type string = int", "const true = false"):
            with self.subTest(decl=decl):
                self.refused(PAINT, sibling="package palette\n" + decl + "\n")
        self.refused(PAINT.replace("day", "string"))
        self.refused(PAINT.replace("func paint", 'import "example.org/palette"\nfunc paint'))

    def test_effects_and_uncertain_literals(self):
        for expr in ('`sky`', r'"s\x6by"', "draw(hue)", "func() string { return hue }()", "*(&hue)"):
            with self.subTest(expr=expr):
                self.refused(PAINT.replace('copyHue + "色"', expr))
        self.refused(PAINT.replace("return tone", "tone += hue; return tone"))
        self.refused(PAINT.replace("if skip", "if skip || draw(hue)"))

    def test_literal_limit(self):
        self.refused(DRAW.replace("sky", "s" * 1025), Reason.EXHAUSTED)
