"""Java drawing lesson fragments are inert source text for the public Inspector."""
import unittest
from unittest.mock import patch

from jstring import Inspector


FILE = "Lesson.java"
BASE = "int tint(long amount){return 3;}"
OVERRIDE = "int tint(long amount){return 7;}"
PASTEL = "int tint(long amount){return 5;}"
CLASSES = (
    "class Brush {" + BASE + "} "
    "class Chalk extends Brush {} "
    "class Pastel extends Brush {" + PASTEL + "} "
    "class Ink extends Brush {" + OVERRIDE + " int tint(int amount){return 9;}} "
)
CHOICE = "Brush pen = new Brush(); if (width > 3) pen = new Ink(); "
CALL = "pen.tint(2)"


def lesson(body=CHOICE, params="int width"):
    return ("// 绘画课\n" + CLASSES + "class Lesson { int draw(" + params + ") { "
            + body + "return " + CALL + "; } }")


def query(view, source, label=CALL, key="receiver_constraints", file=FILE):
    token = label.encode()
    start = source.encode().rindex(token)
    return view.at(file, start, start + len(token), facts=key)["facts"][key]


def fragments(source, fact, role):
    data = source.encode()
    return [data[span["start"]:span["end"]].decode()
            for step in fact["evidence"] if step["role"] == role
            for span in [step["byteOffset"]]]


class ReceiverSets(unittest.TestCase):
    def resolved(self, source, values, sites, methods, partitions=1, *, view=None, call=CALL):
        fact = query(view or Inspector({FILE: source}), source, call)
        self.assertTrue(fact["complete"], fact)
        self.assertFalse(fact["unresolvedCall"])
        self.assertEqual(fact["partitionCount"], partitions)
        self.assertFalse(fact["partitionFallback"])
        self.assertEqual(fact["values"], values)
        self.assertEqual(fact["interval"], {"lower": min(values), "upper": max(values)})
        self.assertEqual(fact["storageType"], "int")
        self.assertEqual(fragments(source, fact, "call"), [call])
        self.assertEqual(fragments(source, fact, "compile-time method"), [BASE])
        self.assertCountEqual(fragments(source, fact, "receiver allocation"), sites)
        self.assertCountEqual(fragments(source, fact, "callee"), methods)
        return fact

    def unresolved(self, source):
        fact = query(Inspector({FILE: source}), source)
        self.assertEqual(fact["partitionCount"], 1)
        self.assertFalse(fact["complete"], fact)
        self.assertTrue(fact["unresolvedCall"])
        self.assertTrue(fact["reasons"])
        self.assertFalse(fact.get("values"))
        self.assertFalse(fact.get("interval"))
        self.assertFalse(fragments(source, fact, "callee"))

    def test_declared_overload_then_runtime_override_at_join(self):
        self.resolved(lesson(), [3, 7], ["new Brush()", "new Ink()"], [BASE, OVERRIDE])

    def test_boolean_partitions_dispatch_independently_at_one_call(self):
        source = lesson(CHOICE.replace("width > 3", "wide"), "boolean wide")
        self.resolved(source, [3, 7], ["new Brush()", "new Ink()"], [BASE, OVERRIDE], 2)

    def test_inherited_body_once_but_both_allocations(self):
        source = lesson(CHOICE.replace("new Ink()", "new Chalk()"))
        self.resolved(source, [3], ["new Brush()", "new Chalk()"], [BASE])

    def test_copy_survives_reassignment_in_either_query_order(self):
        source = lesson(CHOICE + "Brush copy = pen; pen = new Pastel(); int shade = copy.tint(2); ")
        for order in [(CALL, "copy.tint(2)"), ("copy.tint(2)", CALL)]:
            view = Inspector({FILE: source})
            for call in order:
                if call == CALL:
                    self.resolved(source, [5], ["new Pastel()"], [PASTEL], view=view)
                else:
                    self.resolved(source, [3, 7], ["new Brush()", "new Ink()"],
                                  [BASE, OVERRIDE], view=view, call=call)

    def test_null_or_open_arm_blocks_dispatch(self):
        for arm in ["null", "supplied"]:
            with self.subTest(arm=arm):
                self.unresolved(lesson(CHOICE.replace("new Ink()", arm), "int width, Brush supplied"))

    def test_limit_counts_sites_even_when_the_body_is_shared(self):
        def choices(count):
            return lesson("Brush pen = new Brush(); " + "".join(
                f"if (width == {i}) pen = new Brush(); " for i in range(1, count)))

        self.resolved(choices(4), [3], ["new Brush()"] * 4, [BASE])
        self.unresolved(choices(5))

    def test_opt_in_does_not_change_legacy_query_or_cross_snapshots(self):
        source = lesson()
        files = {FILE: source}
        first = Inspector(files)
        legacy = "inferred_constraints"
        before = query(first, source, key=legacy)
        self.assertFalse(before["complete"])
        self.assertTrue(before["unresolvedCall"])
        self.assertFalse(before.get("values"))
        files[FILE] = source.replace("return 7;", "return 6;")
        second = Inspector(files)
        old = self.resolved(source, [3, 7], ["new Brush()", "new Ink()"], [BASE, OVERRIDE], view=first)
        self.resolved(files[FILE], [3, 6], ["new Brush()", "new Ink()"],
                      [BASE, OVERRIDE.replace("7", "6")], view=second)
        self.assertEqual(query(first, source), old)
        self.assertEqual(query(first, source, key=legacy), before)
        fresh = Inspector({FILE: source})
        self.assertEqual(query(fresh, source), old)
        self.assertEqual(query(fresh, source, key=legacy), before)

    def test_shift_uses_the_primitive_signature_without_a_result_cache(self):
        expr = CALL + " << 1"
        source = lesson("Brush pen = width > 3 ? new Brush() : new Ink();").replace(CALL, expr)
        for cap in (4096, 0):
            with self.subTest(cap=cap), patch("jstring.receiver_sets._CACHE_LIMIT", cap):
                view = Inspector({FILE: source})
                answer = query(view, source, expr)
                self.assertTrue(answer["complete"], answer)
                self.assertEqual((answer["values"], answer["storageType"]), ([6, 14], "int"))
                self.assertEqual(query(view, source, CALL)["values"], [3, 7])
                self.assertEqual(query(view, source, expr), answer)

    def test_specializing_unknown_input_never_proves_a_single_target(self):
        source = lesson("Brush pen=wide?input:new Ink();", "boolean wide, Brush input")
        fact = query(Inspector({FILE: source}), source)
        self.assertEqual(fact["partitionCount"], 2)
        self.assertFalse(fact["complete"])
        self.assertTrue(fact["unresolvedCall"])
        self.assertNotIn("values", fact)

    def test_non_java_rejected_even_for_a_literal(self):
        source = "def draw():\n    return 3\n"
        fact = query(Inspector({"lesson.py": source}), source, "3", file="lesson.py")
        self.assertFalse(fact["complete"])
        self.assertEqual(fact["reasons"], ["requires Java receiver flow"])


if __name__ == "__main__":
    unittest.main()
