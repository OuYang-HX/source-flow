"""Every public witness and scalar container belongs to its caller."""
import gc
from unittest import TestCase
from weakref import ref

from jstring import Inspector, Request
from jstring.finite_steps import _Plan
from jstring.inspection import _detach_facts


def containers(value):
    if type(value) in (dict, list):
        yield id(value)
        for nested in value.values() if type(value) is dict else value:
            yield from containers(nested)


class VisitCopyTests(TestCase):
    def test_detach_every_level(self):
        for threshold in ("2", "false"):
            code = ("class Palette { private static final int MAX=2; "
                    "private static boolean fits(int n){return n<MAX;} "
                    "void draw(boolean full){for(int i=0;i<3;i++){ "
                    "assert full || fits(i) : " + threshold + "; } } }")
            lo = code.index("assert")
            q = Request("Palette.java", lo, code.index(";", lo) + 1, "finite_assertions")
            view = Inspector({q.file: code})
            first, second = view.decide_many([q, q])
            self.assertEqual(first.reason.value, "solved")
            self.assertEqual(first, second)
            original = first.answer["facts"]
            self.assertIsNotNone(original[q.fact]["enabled"]["laterFailureWitness"])
            self.assertTrue(original[q.fact]["evidence"])
            for copied in (_detach_facts(original), second.answer["facts"], view.decide(q).answer["facts"]):
                self.assertEqual(original, copied)
                self.assertFalse(set(containers(original)) & set(containers(copied)))
                observed = list(containers(copied))
                self.assertEqual(len(observed), len(set(observed)))

    def test_does_not_keep_per_input_callbacks_alive(self):
        class Observer:
            def __call__(self, kind, node):
                return None

        enabled = gc.isenabled()
        gc.disable()
        try:
            plan = _Plan(("block", ("statement", None)))
            visitor = Observer()
            reference = ref(visitor)
            self.assertEqual(plan.run(visitor), "bypass")
            del visitor
            self.assertIsNone(reference())
        finally:
            if enabled:
                gc.enable()
