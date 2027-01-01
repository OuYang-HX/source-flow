"""Observe all visits to one drawing marker from a named entry."""
from copy import deepcopy
from unittest import TestCase

from tests.test_keyed_protocol import FACT, OPTIONS, PATH, QUEUE, fact, record, review, select


ROUTES = dict(OPTIONS, entry="paint")
SHOW = "def show(k):\n    mark(k)\n"


def route(src, point="mark(k)"):
    return review(None, {PATH: src.encode()}, [record(PATH, src, point)],
                  whole_match=True, facts=FACT, contract=ROUTES)


class KeyedRoutes(TestCase):
    def check(self, report, masks, visits, bad):
        f = fact(report)
        self.assertEqual(f["comparison"], "present" if bad else "absent")
        self.assertEqual(f["stateMasks"], masks)
        self.assertEqual(f["visits"], visits)
        self.assertEqual(f["matching"], bad)
        self.assertEqual(bool(select(report, QUEUE)[0]), bool(bad))

    def test_later_success_does_not_erase_an_earlier_visit(self):
        src = SHOW + """def paint(x, y):
    show(x)
    verify(x)
    show(x)
"""
        self.check(route(src), [3, 3, 3, 3], [2, 2, 2, 2], [0, 1, 2, 3])

    def test_distinct_actuals_at_one_marker(self):
        src = SHOW + """def paint(x, y):
    verify(x)
    show(x)
    if y != 0:
        show(y)
"""
        self.check(route(src), [2, 3, 2, 3], [1, 2, 1, 2], [1, 3])

    def test_swapped_actuals_across_two_helpers(self):
        src = SHOW + """def stripe(a, b):
    verify(b)
    show(a)
def paint(x, y):
    stripe(y, x)
"""
        # One visit can yield either state for two nonzero keys.
        self.check(route(src), [2, 1, 1, 3], [1, 1, 1, 1], [1, 2, 3])

    def test_helper_returns_to_caller_with_updated_state(self):
        src = """def coat(p, q):
    if p == 0:
        return
    verify(q)
def paint(x, y):
    coat(x, y)
    mark(y)
"""
        self.check(route(src, "mark(y)"), [1, 1, 2, 2], [1, 1, 1, 1], [0, 1])

    def test_branch_observation_and_entry_exit(self):
        src = """def panel(k):
    if k != 0:
        mark(k)
def paint(x, y):
    if x == 0:
        return
    verify(y)
    panel(y)
"""
        self.check(route(src), [0, 0, 0, 2], [0, 0, 0, 1], [])

    def test_contradictory_tests_are_not_a_missing_route(self):
        src = """def panel(k):
    if k != 0:
        mark(k)
def paint(x, y):
    if x == 0:
        panel(x)
"""
        self.check(route(src), [0] * 4, [0] * 4, [])

    def test_unconfirmed_routes_stay_queued(self):
        for src, point in (
            (SHOW + "def paint(x, y):\n    verify(x)\n", "mark(k)"),
            (SHOW + "def paint(x, y):\n    mist(x)\n    show(x)\n", "mark(k)"),
            (SHOW + "def stripe(k):\n    stripe(k)\n    show(k)\ndef paint(x, y):\n    stripe(y)\n",
             "mark(k)"),
            (SHOW + "def paint(x, y):\n    verify(y)\n    show(y)\n", "show(y)"),
        ):
            with self.subTest(src=src, point=point):
                report = route(src, point)
                self.assertEqual(fact(report)["comparison"], "unknown")
                self.assertTrue(select(report, QUEUE)[0])

    def test_inconsistent_masks_or_visit_counts_keep_negative_report(self):
        original = route(SHOW + "def paint(x, y):\n    verify(x)\n    show(x)\n    show(x)\n")
        self.check(original, [2] * 4, [2] * 4, [])
        for change in (dict(stateMasks=[2, 3, 2, 2]), dict(stateMasks=[0] * 4),
                       dict(visits=[2, 2, 0, 2]), dict(visits=[2, 2, 2])):
            with self.subTest(change=change):
                altered = deepcopy(original)
                fact(altered).update(change)
                self.assertTrue(select(altered, QUEUE)[0])

    def test_cache_does_not_mix_zero_and_nonzero_inputs(self):
        src = """def show(k):
    if k != 0:
        mark(k)
def paint(x):
    verify(x)
    show(x)
    revoke(x)
    show(x)
"""
        self.check(route(src),[0,3],[0,2],[1])

    def test_unselected_observations_do_not_count(self):
        src = """def show(k):
    mark(7)
    verify(k)
    mark(k)
    revoke(k)
def paint(x):
    show(x)
    show(0)
"""
        self.check(route(src),[2,2],[2,2],[])

    def test_negative_replays_the_bound_call_graph(self):
        from jstring.shape_schema import digest
        original = route(SHOW + "def paint(x, y):\n    verify(x)\n    show(x)\n")
        self.check(original,[2]*4,[1]*4,[])
        for edit in (lambda entry:entry.update(target=0),lambda entry:entry.update(target=100),
                     lambda entry:entry.update(args=[-2]),lambda entry:entry.update(args=[False]),
                     lambda entry:entry.update(args=[]),lambda entry:entry.update(site={})):
            shadow = deepcopy(original)
            f = fact(shadow)
            edit(f["program"][0]["body"][1])
            del f["evidenceTag"]
            f["evidenceTag"] = digest(f)
            self.assertTrue(select(shadow,QUEUE)[0])

    def test_excessive_expansion_and_depth_retain_review(self):
        root = "def paint(x):\n    verify(x)\n    step0(x)\n"
        for depth,repeat in ((6,1),(5,3)):
            calls = ""
            for i in range(depth):
                tail = "show" if i+1==depth else f"step{i+1}"
                calls += f"def step{i}(k):\n"+(f"    {tail}(k)\n"*repeat)
            result = route(SHOW+calls+root)
            self.assertEqual(fact(result)["status"],"exhausted")
            self.assertTrue(select(result,QUEUE)[0])

    def test_batch_is_independent_by_site_policy_and_entry(self):
        from jstring import Inspector,Request
        src = """def show(k):
    mark(4)
    verify(k)
    mark(k)
def paint(x):
    show(x)
def shade(y):
    verify(4)
    show(y)
"""
        def request(name,opts):
            at = src.index(name)
            return Request(PATH,at,at+len(name),FACT,opts)
        items = [request(site,opts) for site in ("mark(k)","mark(4)","verify(k)")
                 for opts in (ROUTES,OPTIONS,dict(ROUTES,entry="shade"),
                              dict(ROUTES,allowed=1),dict(ROUTES,allowed=True),
                              dict(ROUTES,transitions={"verify":[0,1],"revoke":[1,0]}))]
        items.extend((items[0],items[1]))
        view = Inspector({PATH:src})
        answers = view.decide_many(items)
        self.assertEqual([x.to_dict() for x in answers],[view.decide(q).to_dict() for q in items])
        answers[0].answer["facts"][FACT]["stateMasks"].clear()
        self.assertEqual(answers[-2].answer["facts"][FACT]["stateMasks"],[2,2])
        self.assertEqual(answers[-1].answer["facts"][FACT]["stateMasks"],[2,2])
