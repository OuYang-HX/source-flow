from dataclasses import replace
from unittest import TestCase

from jstring import Inspector
from tests.test_input_influence import FILE, answer, fact, req


EXAMPLE = """def blend(day, upper, lower):
    flip: bool = not day
    tone: str = upper if flip else lower
    return tone + '!'
def draw(day):
    label = blend(day, 'pink', 'plum')
    tint(label)
"""


class TextHelpers(TestCase):
    def test_binding_order_type_checks_and_actuals(self):
        self.assertEqual(fact(EXAMPLE)["comparison"], "unknown")
        full = fact(EXAMPLE, helpers="locals")
        self.assertEqual(full["comparison"], "changes")
        self.assertEqual(full["changeWitness"], [0, 1])
        self.assertEqual(fact(EXAMPLE, helpers="locals", model="length")["comparison"], "stable")
        self.assertIn("helper initializer", [e["role"] for e in full["evidence"]])
        self.assertNotIn("pink", str(full))
        code = EXAMPLE.replace("    flip: bool = not day", "    flip = not day")
        for changed in ("flip = flip", "flip = tone", "tone = lower\n    flip = day", "flip = other(day)",
                        "flip = blend(day, upper, lower)", "upper = lower\n    flip = day", "flip: str = day",
                        "unobserved = other(lower)\n    flip = day", "flip = day\n    flip = not day"):
            with self.subTest(changed=changed):
                bad = code.replace("flip = not day", changed)
                self.assertEqual(fact(bad, helpers="locals")["comparison"], "unknown")

    def test_supported_facts_and_cache_separation(self):
        base = req(EXAMPLE)
        opts = {"helpers": "locals"}
        queries = [base, req(EXAMPLE, **opts),
                   replace(base, fact="text_shape", contract=dict(opts, symbol="!", minimum=1, region="trailing")),
                   replace(base, fact="text_structure", contract=dict(opts, model="leader", token="p")),
                   replace(base, fact="argument_sources",
                           contract=dict(opts, boundary="function", choices="composed-text")),
                   req(EXAMPLE, model="symbol", minimum=1, region="leading", symbol="p", **opts),
                   req(EXAMPLE, model="structure", check="leader", token="pi", **opts)]
        queries += queries[::-1]
        files = {FILE: EXAMPLE}
        fresh = [Inspector(files).decide(q).to_dict() for q in queries]
        batch = [d.to_dict() for d in Inspector(files).decide_many(queries)]
        self.assertEqual(fresh, batch)
        self.assertEqual([d["answer"]["facts"][r.fact]["comparison"] for d, r in zip(batch[:7], queries)],
                         ["unknown", "changes", "present", "absent", "varies", "stable", "changes"])

    def test_strict_scope_and_budget(self):
        for options in (dict(helpers="global"), dict(model="boolean", helpers="locals"),
                        dict(helpers=True), dict(model="sql-boolean", nulls="absent", helpers="locals")):
            self.assertEqual(answer(EXAMPLE, **options)["reason"], "invalid_input")
        expanded = EXAMPLE.replace("    flip:", "".join(f"    temp{i} = upper\n" for i in range(7)) + "    flip:")
        self.assertEqual(answer(expanded, helpers="locals")["reason"], "exhausted")

    def test_go_bare_return_and_typed_helper(self):
        go = """package paints
func tile(x string) string { a := x + "h"; return a }
func card(day bool) {
  if day { return }
  label := tile("hi")
  tint(label)
}
"""
        self.assertEqual(fact(go, file="Art.go", helpers="locals")["comparison"], "reach-only")
        self.assertEqual(fact(go, file="Art.go")["comparison"], "unknown")
        for bad in (go.replace("return }", 'return "x" }'), go.replace("return a", "return"),
                    go.replace("a := x", "a := day"), go.replace("return a", "return true")):
            self.assertEqual(fact(bad, file="Art.go", helpers="locals")["comparison"], "unknown")
