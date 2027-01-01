"""Per-input sequences observed inside finite drawing loops."""

from unittest import TestCase

from tests.test_guarded_range import FACT, ask
from tests.test_range_counted import CALL, OPTIONS, drawings


VISITS = dict(OPTIONS, observer="emit")


def inside(ext, src):
    # Keep the counted-loop headers and move the observation after each update.
    src = src.replace(CALL + ";", "").replace(CALL, "")
    separator = "\n        " if ext == "py" else "; "
    return src.replace("y += i", "y += i" + separator + CALL)


class RangeVisits(TestCase):
    def check(self, src, pieces, counts, bounds, first, opts=VISITS, term=CALL, ext="py"):
        f = ask(src, term, opts, "Palette." + ext).answer["facts"][FACT]
        self.assertEqual(f["comparison"], "absent" if first is None else "present", f.get("reasons"))
        self.assertEqual((f["reached"], f["observations"], f["below"], f["above"]), counts)
        self.assertEqual((f["minimum"], f["maximum"]), bounds)
        self.assertEqual(f["firstViolation"], first)
        self.assertEqual(f["pieces"], pieces)

    def test_ten_syntaxes_count_visits_instead_of_only_inputs(self):
        pieces = [[1, 1, [0]], [2, 2, [0, 1]], [3, 3, [0, 1, 3]], [4, 4, [0, 1, 3, 6]]]
        for ext, src in drawings():
            with self.subTest(ext=ext):
                self.check(inside(ext, src), pieces, (4, 10, 4, 3), (0, 6),
                           dict(input=1, visit=1, value=0),
                           opts=dict(VISITS, minAllowed=1, maxAllowed=2), ext=ext)

    def test_continue_and_break_merge_only_equal_visit_sequences(self):
        source = """def draw(x):
    y = 0
    for i in range(x):
        if i == 1:
            continue
        if i == 3:
            break
        y += i
        emit(y)
"""
        pieces = [[1, 2, [0]], [3, 4, [0, 2]]]
        self.check(source, pieces, (4, 6, 0, 0), (0, 2), None)
        self.check(source, pieces, (4, 6, 0, 2), (0, 2), dict(input=3, visit=2, value=2),
                   opts=dict(VISITS, maxAllowed=1))

    def test_capture_observes_updates_on_the_following_visit(self):
        source = """def draw(x):
    y = 0
    for i in range(4):
        emit(y + 1)
        if x < 0:
            y = y + 2
        else:
            y = 1 + y
"""
        opts = dict(VISITS, selection="capture", maxAllowed=4)
        del opts["argument"]
        self.check(source, [[-2, -1, [1, 3, 5, 7]], [0, 4, [1, 2, 3, 4]]],
                   (7, 28, 0, 4), (1, 7), dict(input=-2, visit=3, value=5),
                   opts=opts, term="y + 1")

    def test_no_visits_missing_or_wrong_observer_and_unproved_effects(self):
        source = inside("py", dict(drawings())["py"])
        for src, opts in (
            (source.replace("range(x)", "range(0)"), VISITS),
            (source, OPTIONS),
            (source, dict(VISITS, observer="stamp")),
            (source.replace(CALL, "blend(y)\n        " + CALL), VISITS),
        ):
            with self.subTest(src=src, opts=opts):
                result = ask(src, CALL, opts, "Palette.py")
                self.assertEqual(result.answer["facts"][FACT]["comparison"], "unknown")

    def test_budget_exhaustion_does_not_publish_a_partial_verdict(self):
        src = inside("py", dict(drawings())["py"]).replace("range(x)", "range(65)")
        result = ask(src, CALL, VISITS, "Palette.py")
        self.assertEqual(result.reason.value, "exhausted")
