"""Availability of a drawing expression at one selected source position."""
from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_review_contract import record


FACT = "expression_reuse"
QUEUE = "expression-reuse"
OPTIONS = dict(property="available", model="integers")
PATH = "palette.py"
TERM = "x + y"


def paint(prefix="", term=TERM):
    return "def paint(x, y):\n" + prefix + "    return " + term + "\n"


def pair(old, new):
    return review({PATH: old.encode()}, {PATH: new.encode()}, [record(PATH, new, TERM)],
                  before_records=[record(PATH, old, TERM)], whole_match=True,
                  facts=FACT, contract=OPTIONS)


class ExpressionReuseQueue(TestCase):
    def check(self, source, expected, prop="available", path=PATH, term=TERM):
        start = source.encode().rindex(term.encode())
        request = Request(path, start, start + len(term.encode()), FACT, dict(OPTIONS, property=prop))
        fact = Inspector({path: source}).decide(request).answer["facts"][FACT]
        self.assertEqual(fact["comparison"], expected, fact.get("reasons"))

    def test_each_branch_can_hold_the_sum_in_a_different_local(self):
        source = paint("    if x > 0:\n        warm = x + y\n    else:\n        cool = x + y\n")
        self.check(source, "present")
        self.check(source, "present", "possible")

    def test_only_one_path_retains_the_sum(self):
        source = paint("    ink = x + y\n    if x > 0:\n        ink = 4\n")
        self.check(source, "absent")
        self.check(source, "present", "possible")

    def test_java_branch_locals_are_out_of_scope_at_return(self):
        source = """class Palette {
    static int paint(int x, int y) {
        if (x > 0) { int warm = x + y; }
        else { int cool = x + y; }
        return x + y;
    }
}"""
        for prop in ("available", "possible"):
            with self.subTest(prop=prop):
                self.check(source, "absent", prop, "Palette.java")

    def test_input_copy_preserves_the_original_operand(self):
        prefix = "    shade = x\n    ink = x + y\n    x = 3\n"
        self.check(paint(prefix), "absent")
        self.check(paint(prefix, "shade + y"), "present", term="shade + y")

    def test_result_copy_survives_overwrite(self):
        prefix = "    ink = x + y\n    saved = ink\n    ink = 3\n"
        self.check(paint(prefix), "present")
        self.check(paint(prefix + "    saved = 4\n"), "absent")

    def test_either_revision_with_a_recomputation_stays_queued(self):
        plain = paint()
        repeated = paint("    ink = x + y\n")
        self.assertFalse(select(pair(plain, plain), QUEUE)[0])
        for old, new in ((plain, repeated), (repeated, plain), (repeated, repeated)):
            with self.subTest(old=old, new=new):
                self.assertTrue(select(pair(old, new), QUEUE)[0])

    def test_replay_rejects_missing_program_or_forged_path_evidence(self):
        source = paint("    ink = x + y\n    ink = 4\n")
        original = pair(source, source)
        self.assertFalse(select(original, QUEUE)[0])
        for side in ("before", "after"):
            for key in ("program", "coverage", "paths"):
                with self.subTest(side=side, key=key):
                    report = deepcopy(original)
                    f = report["items"][0][side]["facts"][FACT]
                    if key == "program":
                        del f[key]
                    else:
                        f[key] = None
                    f["evidenceTag"] = digest({k: v for k, v in f.items() if k != "evidenceTag"})
                    self.assertTrue(select(report, QUEUE)[0])
