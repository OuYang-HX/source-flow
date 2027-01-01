"""Public keyed-state decisions on numbered classroom paint swatches."""

from copy import deepcopy
from textwrap import indent
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_queue import select
from tests.test_review_contract import record


PATH, FACT, QUEUE = "paint.py", "handle_state", "handle-state"
OPTIONS = dict(model="keyed", branches="zero-tests", use="mark",
               transitions={"verify": [1, 1], "revoke": [0, 0]}, allowed=2)


def page(body, target="mark(x)", params="x, y", helpers=""):
    src = helpers + f"def paint({params}):\n" + indent(body + "\n" + target, "    ") + "\n"
    return review(None, {PATH: src.encode()}, [record(PATH, src, target)],
                  whole_match=True, facts=FACT, contract=OPTIONS)


def fact(report):
    return report["items"][0]["after"]["facts"][FACT]


class KeyedProtocol(TestCase):
    def check(self, report, bad):
        f = fact(report)
        self.assertEqual(f["comparison"], "present" if bad else "absent")
        self.assertEqual(f["matching"], bad)
        self.assertEqual(bool(select(report, QUEUE)[0]), bool(bad))

    def test_each_read_of_one_parameter_has_the_same_key(self):
        self.check(page("verify(x)\nrevoke(x)\nverify(x)"), [])
        self.check(page("verify(x)\nverify(x)\nrevoke(x)"), [0, 1, 2, 3])

    def test_independent_nonzero_parameters_can_coincide_or_differ(self):
        # In row 11, equal keys can erase approval, distinct keys can miss it.
        self.check(page("verify(x)\nrevoke(y)"), [0, 3])
        self.check(page("verify(y)"), [1, 2, 3])

    def test_nonzero_key_can_match_a_literal_but_need_not(self):
        self.check(page("verify(x)\nrevoke(7)"), [2, 3])
        self.check(page("verify(7)\nrevoke(y)", target="mark(7)"), [1, 3])
        self.check(page("verify(x)", target="mark(7)"), [0, 1, 2, 3])

    def test_returned_rows_do_not_reach_the_observation(self):
        self.check(page("if x == 0:\n    return\nverify(x)\nrevoke(y)"), [3])
        self.check(page("if y != 0:\n    return\nverify(y)\nif x != 0:\n    return"), [])

    def test_helper_arguments_keep_caller_identity(self):
        helpers = "def tint(a, b):\n    verify(a)\n    revoke(b)\n"
        self.check(page("tint(x, y)", helpers=helpers), [0, 3])
        self.check(page("tint(x, x)", helpers=helpers), [0, 1, 2, 3])
        self.check(page("tint(y, x)\nverify(x)", helpers=helpers), [])

    def test_no_parameters_has_one_input(self):
        self.check(page("verify(4)\nrevoke(3)", target="mark(4)", params=""), [])
        self.check(page("verify(4)\nrevoke(4)", target="mark(4)", params=""), [0])

    def test_unresolved_helper_stays_queued(self):
        report = page("verify(x)\nshade(y)")
        self.assertEqual(fact(report)["comparison"], "unknown")
        self.assertTrue(select(report, QUEUE)[0])

    def test_invalid_tables_are_rejected(self):
        src = "def paint(x, y):\n    verify(x)\n    mark(x)\n"
        start = src.index("mark(x)")
        view = Inspector({PATH: src})
        for table in ({}, {"verify": [1, 2]}, {"verify": [1, 1], "revoke": [0]},
                      {"verify": [False, 1]}, {"mark": [0, 1]}):
            with self.subTest(table=table):
                req = Request(PATH, start, start + len("mark(x)"), FACT, dict(OPTIONS, transitions=table))
                self.assertEqual(view.decide(req).reason.value, "invalid_input")

    def test_compare_all_four_inputs_with_concrete_tables(self):
        from itertools import product
        from random import Random
        from jstring.keyed_states import summarize
        rand = Random(203)
        for _ in range(32):
            width = rand.randrange(1,9)
            spec = dict(allowed=rand.randrange(1<<width),
                        transitions=[[rand.randrange(width) for _ in range(width)] for _ in range(3)])
            trace = [dict(key=rand.randrange(-4,4),role="transition",operation=rand.randrange(3))
                     for _ in range(rand.randrange(23))]
            trace.append(dict(key=rand.randrange(-4,4),role="use"))
            result = summarize(spec,[dict(events=trace,exit=None,rows=range(16))],4)
            # All literals and two other values. Other non-target aliases
            # have no shared effect on the state of the selected board.
            seen = [0]*16
            for args in product(range(6),repeat=4):
                states = [0]*6
                def resolve(e):
                    k = e["key"]
                    return args[-k-1] if k<0 else k
                for event in trace[:-1]:
                    i = resolve(event)
                    states[i] = spec["transitions"][event["operation"]][states[i]]
                row = sum((k!=0)<<i for i,k in enumerate(reversed(args)))
                seen[row] |= 1<<states[resolve(trace[-1])]
            self.assertEqual(result["stateMasks"],seen)
            self.assertEqual(result["matching"],[i for i,s in enumerate(seen) if s & ~spec["allowed"]])

    def test_rehashed_invalid_operation_and_mask_are_retained(self):
        from jstring.shape_schema import digest
        original = page("verify(x)")
        for edit in (lambda f:f["stateMasks"].clear(),lambda f:f.update(machine={}),
                     lambda f:f["paths"][0]["events"][0].update(operation=90),
                     lambda f:f["paths"][0]["events"][0].update(key=-4),
                     lambda f:f["paths"][0]["events"][0].update(key=-2)):
            changed = deepcopy(original)
            f = fact(changed)
            edit(f)
            del f["evidenceTag"]
            f["evidenceTag"] = digest(f)
            self.assertTrue(select(changed,QUEUE)[0])

    def test_marker_classification_is_a_separate_question(self):
        self.assertTrue(select(page("verify(x)"),"handle-observations")[0])

    def test_modified_negative_evidence_stays_queued(self):
        original = page("if y == 0:\n    verify(x)\nelse:\n    verify(x)")
        self.check(original, [])
        for edit in (lambda f: f.update(matching=[0]), lambda f: f["paths"].pop(),
                     lambda f: f["paths"].append(deepcopy(f["paths"][0]))):
            changed = deepcopy(original)
            edit(fact(changed))
            self.assertTrue(select(changed, QUEUE)[0])
