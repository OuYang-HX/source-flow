"""Compare selected ribbon positions within each reachable drawing call."""
from unittest import TestCase

from jstring.review import review
from jstring.review_queue import select
from tests.test_review_contract import record


FACT = "argument_uniqueness"
QUEUE = "argument-uniqueness"
OPTIONS = dict(model="integers", domains=[[-2, 2]], arity=4, positions=[0, 2])
PANEL = "art/panel.py"
HELPER = "art/tones.py"
CALL = "ribbon(a,1,b,2)"


def drawing(prefix):
    return {PANEL: "def paint(x):\n    a = x\n    " + prefix.replace("\n", "\n    ") +
            "\n    " + CALL + "\n"}


def pair(before, after, **options):
    return review({k: v.encode() for k, v in before.items()},
                  {k: v.encode() for k, v in after.items()},
                  [record(PANEL, after[PANEL], CALL)],
                  before_records=[record(PANEL, before[PANEL], CALL)],
                  whole_match=True, facts=FACT, contract=dict(OPTIONS, **options))


class ArgumentUniquenessQueue(TestCase):
    def check(self, report, old, new):
        item, = report["items"]
        self.assertEqual(item["before"]["facts"][FACT]["comparison"], old)
        self.assertEqual(item["after"]["facts"][FACT]["comparison"], new)
        self.assertEqual(bool(select(report, QUEUE)[0]), (old, new) != ("absent", "absent"))

    def test_only_selected_positions_matter(self):
        # At x=1 the first position repeats the second, outside the chosen pair.
        self.check(pair(drawing("b = x + 1"), drawing("b = x - 1")), "absent", "absent")

    def test_one_endpoint_witness_keeps_either_revision(self):
        separate = drawing("b = 3")
        equal_once = drawing("b = 2")
        self.check(pair(separate, equal_once), "absent", "present")
        self.check(pair(equal_once, separate), "present", "absent")
        self.check(pair(equal_once, equal_once), "present", "present")

    def test_equality_must_survive_the_branch_guard(self):
        # x and -x coincide only at zero.
        guarded = drawing("if x == 0:\n    return\nb = 0 - x")
        changed = drawing("if x < 0:\n    return\nb = 0 - x")
        self.check(pair(guarded, changed), "absent", "present")

    def test_unreachable_or_unresolved_call_is_not_a_negative_proof(self):
        separate = drawing("b = x + 1")
        for prefix in ("if x <= 2:\n    return\nb = x + 1", "b = tint(x)"):
            with self.subTest(prefix=prefix):
                self.check(pair(separate, drawing(prefix)), "absent", "unknown")

    def test_helper_only_changes_and_missing_definition(self):
        panel = "from tones import tint\n" + drawing("b = tint(x)")[PANEL]
        old = {PANEL: panel, HELPER: "def tint(t):\n    return t + 1\n"}
        for expression, expected in (("t + 2", "absent"), ("t", "present"), (None, "unknown")):
            with self.subTest(expression=expression):
                new = {PANEL: panel}
                if expression:
                    new[HELPER] = f"def tint(t):\n    return {expression}\n"
                self.check(pair(old, new, helpers="snapshot"), "absent", expected)

    def test_caller_changes_which_helper_inputs_arrive(self):
        files = {PANEL: "from tones import tint\n" + drawing("b = tint(x)")[PANEL],
                 HELPER: "def tint(t):\n    return 0 - t\n"}
        board = "art/board.py"
        caller = "from panel import paint\ndef draw(n):\n    paint(n + 3)\n"
        before = {**files, board: caller}
        after = {**files, board: caller.replace("n + 3", "n + 2")}
        page = pair(before, after, helpers="snapshot", callers="snapshot")
        self.check(page, "absent", "present")
