"""Local binding paths on inert, self-contained Python teaching text."""
import json
import unittest
from collections import Counter
from textwrap import indent

from evaluation.quality import binding_paths as oracle
from jstring import Inspector
from jstring.binding_paths import describe
from jstring.dataflow import DataFlow
from jstring.structure import enclosing
from jstring.typed_calls import TypedCalls


def select(source, *, view=None, file="Chart.py"):
    before, name, after = source.split("§")
    if view is None:
        view = Inspector({file: before + name + after})
    ev = view.evaluator
    node = ev.exact_node(file, len(before.encode()), len((before + name).encode()))
    unit = view._unit(enclosing(node), ev.language_of(file))
    flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)
    return flow, file, node, unit


def answer(body):
    source = "def show(tone, light):\n" + indent(body, "    ")
    return describe(*select(source))


class BindingPathTests(unittest.TestCase):
    def test_frozen_states_and_abstentions(self):
        cases = oracle.cases()
        self.assertEqual(oracle.inventory(cases)["sha256"],
                         "8832f0736356bfa4eae0c56a77fbe67bb6b926d655e35b471a35bdc4af68fb72")
        self.assertEqual(Counter(row["expected"] for row in cases),
                         dict(assigned=30, missing=16, mixed=15, unknown=20))
        report = oracle.run()
        self.assertEqual(report["grades"][oracle.NEW], dict(matched=61, protected=20))

    def test_exact_site_and_detached_coordinates(self):
        args = select("# 调色\ndef show():\n    return §色阶§\n    色阶 = 4")
        first = describe(*args)
        self.assertEqual(first["status"], "missing")
        self.assertEqual((first["scope"], first["line"]), ("function", 3))
        self.assertIs(first["conditional"], False)
        self.assertEqual([(v["role"], v["line"]) for v in first["evidence"]],
                         [("lexical-binding", 4), ("read", 3)])
        self.assertEqual(first["byteOffset"], first["evidence"][-1]["byteOffset"])
        self.assertNotIn("色阶", json.dumps(first, ensure_ascii=False))
        first["evidence"][-1]["byteOffset"].clear()
        self.assertEqual(describe(*args)["evidence"][-1]["byteOffset"], first["byteOffset"])

    def test_short_circuit_and_failure_before_use(self):
        for guard, expected in (("True or light", "assigned"), ("tone and False", "missing"),
                                ("not (False and light)", "assigned"),
                                ("True if light else True", "assigned")):
            with self.subTest(guard=guard):
                self.assertEqual(answer(f"if {guard}: chip = 2\nreturn §chip§")["status"], expected)
        self.assertEqual(answer("return (not False or §tone§)")["status"], "unknown")
        self.assertEqual(answer("if tone: chip=2\ntry:\n    k = chip\nexcept:\n    return §chip§")
                         ["status"], "missing")
        self.assertEqual(answer("del tone, light\nreturn §light§")["status"], "missing")

    def test_loop_exit_kinds_and_multiple_observations(self):
        twice = answer("for index in (4, 7):\n    stripe = §tone§\n    del tone")
        self.assertEqual(twice["status"], "mixed")
        self.assertIs(twice["conditional"], False)
        self.assertEqual(sum(e["role"] == "read" for e in twice["evidence"]), 1)
        self.assertEqual(answer("for k in [1]:\n    try: break\n    finally: continue\n"
                                "else: chip = 4\nreturn §chip§")["status"], "assigned")
        self.assertEqual(answer("while tone:\n    for k in []: pass\n    else: continue\n"
                                "    chip = 2\nreturn §chip§")["status"], "missing")

    def test_exception_cleanup_and_context_entry(self):
        nested = answer("try:\n    try: return light\n    finally: del light\n"
                        "finally:\n    return §light§")
        self.assertEqual(nested["status"], "missing")
        caught = answer("try:\n    try: raise light\n    except Exception as tone: return 1\n"
                        "finally:\n    tip = §tone§")
        self.assertEqual(caught["status"], "mixed")
        self.assertTrue(caught["conditional"])
        self.assertIn("handler-cleanup", {e["role"] for e in caught["evidence"]})
        self.assertEqual(answer("try:\n    x = y,z = light\nexcept:\n    return §x§")["status"],
                         "assigned")
        self.assertEqual(answer("with tone as (x,y): pass\nreturn §y§")["status"], "mixed")
        self.assertEqual(answer("try:\n    assert False\nexcept:\n    del tone\nreturn §tone§")
                         ["status"], "mixed")

    def test_scope_protection_and_private_spelling_collision(self):
        method = ("class Frame:\n    def draw(self, __index, tone):\n"
                  "        if tone: row = 2\n        else: del _Frame__index\n        return §row§")
        self.assertEqual(describe(*select(method))["status"], "unknown")
        self.assertEqual(describe(*select("class Frame:\n    def show(self, tone): return §tone§"))
                         ["status"], "assigned")
        for body in ("try:\n    r,(g,b) = tone\nexcept:\n    return §r§",
                     "try: raise light\nexcept* Exception as tone: pass\nreturn §tone§",
                     "if tone: break\nreturn §light§", "return tone(§tone§=light)",
                     "return tone.§light§", "return [§tone§ for tone in light]"):
            with self.subTest(body=body):
                result = answer(body)
                self.assertEqual(result["status"], "unknown")
                self.assertFalse(result["complete"])
                self.assertTrue(result["reasons"])
                self.assertEqual(result["evidence"], [])

    def test_identity_and_language_are_checked_before_transfers(self):
        text = "def show(line):\n    return §line§"
        file = "Chart.py"
        original = Inspector({file: text.replace("§", "")})
        before = select(text, view=original)
        changed = text.replace("line):", "step):")
        updated = original.updated({file: changed.replace("§", "")})
        after = select(changed, view=updated)
        self.assertEqual(describe(*before)["status"], "assigned")
        self.assertEqual(describe(*after)["status"], "unknown")
        self.assertEqual(describe(*after[:2], before[2], after[3])["status"], "unknown")
        self.assertEqual(describe(*before[:3], after[3])["status"], "unknown")
        self.assertEqual(describe(*before)["status"], "assigned")
        self.assertEqual(describe(*select("function show(tone){ return §tone§ }", file="Chart.js"))
                         ["status"], "unknown")

    def test_structural_budgets_leave_no_partial_status(self):
        bodies = ("".join(f"if tone: p{i}=2\n" for i in range(7)),
                  "".join(f"p{i}=1\n" for i in range(70)), "tone=2\n" * 70,
                  "for step in [" + "0," * 33 + "]: pass\n",
                  "a=" * 17 + "0\n", "pass\n" * 2200)
        for index, body in enumerate(bodies):
            with self.subTest(index=index):
                result = answer(body + "return §tone§")
                self.assertEqual((result["status"], result["complete"]), ("unknown", False))
                self.assertIn("limit", result["reasons"][0])
                self.assertEqual(result["evidence"], [])
