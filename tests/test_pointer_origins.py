"""Hand-counted positions in two independent drawing strips. No native execution."""

from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_review_contract import record


FACT, QUEUE = "pointer_origin", "pointer-origin"
DIFF = dict(selection="difference", argument=0, inputs="zero")
PAIR = dict(selection="pair", originArgument=0, argument=1, inputs="zero", expect="same-array")
POSITION = dict(PAIR, expect="same-position")
SUBTRACT = "emit(right - left)"
HANDOFF = "emit(left,right)"


def drawing(body, params, site):
    return f"""void draw({params}) {{
    int base[4] = {{1,2,3,4}};
    int other[4] = {{1,2,3,4}};
    int *left = &base[1];
    int *right = left;
    {body}
    {site};
}}
"""


class PointerOrigins(TestCase):
    def check(self, body, expected, differences=None, options=DIFF, params="int x, int y"):
        site = SUBTRACT if options["selection"] == "difference" else HANDOFF
        for ext in ("c", "cpp"):
            with self.subTest(ext=ext, body=body, options=options):
                path = "Page." + ext
                source = drawing(body, params, site)
                start = source.encode().index(site.encode())
                req = Request(path, start, start + len(site), FACT, options)
                fact = Inspector({path: source}).decide(req).answer["facts"][FACT]
                self.assertEqual(fact["comparison"], expected, fact.get("reasons"))
                if differences is not None:
                    self.assertEqual(fact["reachedCount"], len(differences))
                    self.assertEqual(fact["separateCount"], differences.count(None))
                    self.assertEqual(fact["differences"], differences)

    def test_copy_and_one_past_position(self):
        self.check("right = base + 4;", "absent", [3], params="void")
        self.check("left = &base[4]; right = right - 1;", "absent", [-4], params="void")
        self.check("right = &other[1];", "present", [None], params="void")

    def test_rows_use_first_parameter_as_low_bit(self):
        body = """if (x) { right = &other[2]; }
    if (y != 0) { left = other + 3; }"""
        for options in (DIFF, PAIR, POSITION):
            self.check(body, "present", [0, None, None, -1], options)

    def test_exit_filters_rows_before_computing_differences(self):
        body = """if (x == 0) { return; }
    right = base + 3;
    if (y) { right = base; }"""
        self.check(body, "absent", [2, -1])
        self.check(body, "absent", [2, -1], PAIR)
        self.check(body, "present", [2, -1], POSITION)

    def test_correlated_rebinding_restores_position(self):
        body = """if (x != 0) { right = other + 2; }
    if (x) { left = &other[2]; }"""
        self.check(body, "absent", [0, 0, 0, 0], POSITION)

    def test_unknown_reachable_path_or_invalid_intermediate(self):
        self.check("if (y) { right = choose(); }", "unknown")
        self.check("right = (base + 5) - 2;", "unknown")
        self.check("right = (base - 1) + 1;", "unknown")
        self.check("if (x) { return; } if (x == 0) { return; }", "unknown")

    def test_input_and_branch_budgets(self):
        self.check("", "unknown", params="int x, int y, int z, int w, int t")
        guard = "if (x) { right = left; }\n"
        self.check(guard * 16, "absent", [0] * 4)
        self.check(guard * 17, "unknown")

    def test_queue_replays_resigned_row_evidence(self):
        path = "Page.c"
        src = drawing("if (x) { right = base + 3; }", "int x, int y", SUBTRACT)
        hit = record(path, src, SUBTRACT)
        files = {path: src.encode()}
        report = review(files, files, [hit], before_records=[hit], whole_match=True,
                        facts=FACT, contract=DIFF)
        self.assertFalse(select(report, QUEUE)[0])
        for side in ("before", "after"):
            for change in (dict(differences=[0, 0, 2, 2]), dict(separateCount=False),
                           dict(reachedCount=3)):
                with self.subTest(side=side, change=change):
                    bad = deepcopy(report)
                    fact = bad["items"][0][side]["facts"][FACT]
                    fact.update(change)
                    fact["evidenceTag"] = digest({k: v for k, v in fact.items() if k != "evidenceTag"})
                    self.assertTrue(select(bad, QUEUE)[0])
