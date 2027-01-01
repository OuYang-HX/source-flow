"""Independent pencil callbacks sharing numbered classroom drawing tiles."""

from copy import deepcopy
from random import Random
from textwrap import indent
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_review_contract import record


PATH, FACT, QUEUE = "tiles.py", "call_contexts", "call-contexts"
OPTIONS = dict(model="callback-overlap", branches="zero-tests", protection="locks",
               register="listen", read="look", write="mark", enter="cover", leave="uncover")
FIRST, SECOND = "listen(7, first)", "listen(9, second)"


def sketch(first, second, helpers=""):
    return (helpers + "def first(v):\n" + indent(first, "    ") +
            "\ndef second(v):\n" + indent(second, "    ") +
            f"\ndef sketch():\n    {FIRST}\n    {SECOND}\n")


def page(src, point=FIRST, mode="locks"):
    return review(None, {PATH: src.encode()}, [record(PATH, src, point)], whole_match=True,
                  facts=FACT, contract=dict(OPTIONS, protection=mode))


def fact(report):
    return report["items"][0]["after"]["facts"][FACT]


class CallbackOverlap(TestCase):
    def check(self, src, expected, point=FIRST, mode="locks"):
        report = page(src, point, mode)
        f = fact(report)
        self.assertEqual(f["comparison"], "present" if expected else "absent")
        self.assertEqual(f["matching"], expected)
        self.assertEqual(len(f["registrations"]), 2)
        for row in f["registrations"]:
            self.assertTrue({"scope", "site", "channel", "paths"} <= row.keys())
        self.assertEqual(len(f["witnesses"]), 4)
        self.assertEqual([i for i, item in enumerate(f["witnesses"]) if item is not None], expected)
        self.assertEqual(bool(select(report, QUEUE)[0]), bool(expected))
        return report

    def unknown(self, src, point=FIRST):
        report = page(src, point)
        self.assertEqual(fact(report)["comparison"], "unknown")
        self.assertTrue(select(report, QUEUE)[0])

    def test_independent_keys_and_selected_order(self):
        self.check(sketch("mark(v)", "look(v)"), [0, 3])
        src = sketch("mark(v)", "look(4)")
        self.check(src, [2, 3])
        self.check(src, [1, 3], SECOND)
        self.check(sketch("look(0)", "mark(v)"), [0, 2])

    def test_read_pairs_and_distinct_tiles(self):
        self.check(sketch("look(v)", "look(v)"), [])
        self.check(sketch("mark(2)", "mark(3)"), [])
        self.check(sketch("mark(3)", "mark(3)"), [0, 1, 2, 3])

    def test_lock_intersection_at_the_access(self):
        left = "cover(1)\ncover(2)\nmark(5)\nuncover(2)\nuncover(1)"
        right = "cover(2)\ncover(3)\nlook(5)\nuncover(3)\nuncover(2)"
        self.check(sketch(left, right), [])
        self.check(sketch(left, right.replace("(2)", "(4)")), [0, 1, 2, 3])
        self.check(sketch(left + "\nmark(5)", right), [0, 1, 2, 3])

    def test_mask_depends_on_selected_channel_and_is_idempotent(self):
        src = sketch("cover(9)\ncover(9)\nmark(2)\nuncover(9)", "look(2)")
        self.check(src, [], mode="mask")
        self.check(src, [0, 1, 2, 3], SECOND, "mask")
        self.check(src.replace("cover(9)", "cover(7)"), [0, 1, 2, 3], mode="mask")

    def test_early_exits_preserve_the_other_rows(self):
        src = sketch("if v == 0:\n    return\nmark(1)", "if v != 0:\n    return\nlook(1)")
        self.check(src, [2])
        self.check(src, [1], SECOND)

    def test_helper_arguments_bind_per_call(self):
        helper = "def paint(k):\n    cover(k)\n    mark(3)\n    uncover(k)\n"
        src = sketch("paint(6)", "cover(6)\nlook(3)\nuncover(6)", helper)
        self.check(src, [])
        self.check(src.replace("paint(6)", "paint(8)"), [0, 1, 2, 3])

    def test_invalid_lock_sequences_on_either_side(self):
        for body in ("cover(1)\ncover(1)\nmark(3)\nuncover(1)\nuncover(1)",
                     "uncover(1)\nmark(3)", "cover(1)\nmark(3)",
                     "cover(1)\nif v == 0:\n    return\nuncover(1)\nmark(3)",
                     "cover(v)\nmark(3)\nuncover(v)"):
            with self.subTest(body=body):
                self.unknown(sketch(body, "look(3)"))
                self.unknown(sketch("look(3)", body))

    def test_selection_registration_and_policy_boundaries(self):
        src = sketch("mark(2)", "look(2)")
        self.unknown(src, "mark(2)")
        self.unknown(src.replace(SECOND, "listen(7, second)"))
        self.unknown(src.replace(SECOND, "listen(9, missing)"))
        self.unknown(src.replace(FIRST, "listen(7, missing)"), SECOND)
        view = Inspector({PATH: src})
        start = src.index(FIRST)
        for change in (dict(protection="other"), dict(branches="all"), dict(enter="mark"),
                       dict(register="paint.listen")):
            req = Request(PATH, start, start + len(FIRST), FACT, dict(OPTIONS, **change))
            self.assertEqual(view.decide(req).reason.value, "invalid_input")

    def test_changed_evidence_stays_for_review(self):
        original = self.check(sketch("cover(4)\nmark(1)\nuncover(4)",
                                     "cover(4)\nlook(1)\nuncover(4)"), [])
        for change in (lambda f: f["registrations"].pop(),
                       lambda f: f["registrations"][0].update(scope={}),
                       lambda f: f["registrations"][1].update(site={}),
                       lambda f: f["registrations"][1].update(paths=[]),
                       lambda f: f["witnesses"].__setitem__(2, {}),
                       lambda f: f.update(matching=[1])):
            altered = deepcopy(original)
            change(fact(altered))
            self.assertTrue(select(altered, QUEUE)[0])

    def test_rehashed_invalid_negative_does_not_clear(self):
        original = self.check(sketch("cover(4)\nmark(1)\nuncover(4)",
                                     "cover(4)\nlook(1)\nuncover(4)"), [])
        for change in (lambda ev: ev[0].update(key=True),
                       lambda ev: ev[0].update(key=-1),
                       lambda ev: ev[0].update(role="new"),
                       lambda ev: ev[1].update(sites=ev[0]["sites"]),
                       lambda ev: ev.pop(2),
                       lambda ev: ev.__delitem__(slice(0,3,2))):
            altered = deepcopy(original)
            f = fact(altered)
            change(f["registrations"][1]["paths"][0]["events"])
            del f["evidenceTag"]
            f["evidenceTag"] = digest(f)
            self.assertTrue(select(altered, QUEUE)[0])

    def test_first_witness_matches_independent_concrete_keys(self):
        from jstring.callback_overlap import _index, _pair
        rand = Random(421)
        def events():
            return [(i*2, rand.choice(("read","write")), rand.randrange(-1,5),
                     frozenset(rand.sample(range(5),rand.randrange(5))))
                    for i in range(rand.randrange(9))]
        def values(k):
            return {k} if k>=0 else {1,2,3,4,5,6}
        for _ in range(500):
            left,right = events(),events()
            for locks in (True,False):
                expected = next(([i,j] for i,m,k,h in left for j,n,q,g in right
                                 if "write" in (m,n) and values(k)&values(q)
                                 and (not h&g if locks else 3 not in h)),None)
                self.assertEqual(_pair(left,_index(right,locks),locks,3),expected)

    def test_distinct_event_streams_share_only_key_identity(self):
        src = sketch("mark(v)","look(3)")
        rows = fact(page(src))["registrations"]
        self.assertEqual([[e["role"] for e in row["paths"][0]["events"]] for row in rows],
                         [["write"],["read"]])
        self.assertEqual(fact(page(src,SECOND))["registrations"],rows[::-1])
