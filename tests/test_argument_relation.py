from copy import deepcopy
import json
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select

PATH = "page.py"
FACT = "argument_relation"
QUEUE = "argument-relation"
BOX = dict(model="window", minParameter=0, maxParameter=10)


def page(args, *, params="x", helpers="", calls="", prefix=""):
    text = f"draw({args})"
    source = f"{helpers}def paint({params}):\n    {prefix}{text}\n{calls}"
    pos = source.encode().rindex(text.encode())
    return source, text, pos, pos+len(text.encode())


def decide(pair, **kwargs):
    source, _, a, b = pair
    query = Request(PATH, a, b, FACT, dict(BOX, **kwargs))
    return Inspector({PATH: source}).decide(query).to_dict()


def fact(pair, **options):
    return decide(pair, **options)["answer"]["facts"][FACT]


def report(pair, include=False):
    source, text, a, b = pair
    row = dict(file=PATH, ruleId="coordinates", text=text, range=dict(byteOffset=dict(start=a, end=b)))
    return review(None, {PATH: source.encode()}, [row], whole_match=True, facts=FACT,
                  include_values=include, contract=BOX)


class Relations(TestCase):
    def test_shared_reads_and_callers(self):
        result = fact(page("x, 10-x, 10"))
        self.assertEqual((result["comparison"], result["numeric"]["minimumMargin"]), ("absent", 0))
        self.assertEqual(result["numeric"]["independentMinimum"], -10)
        pair = page("x, y, 10", params="x, y",
                    calls="def ink(): paint(1, 9)\ndef sky(): paint(8, 2)\n")
        answer = fact(pair)
        self.assertEqual((answer["callerCases"], answer["invocations"], answer["openParameters"]), (2, 2, 0))
        self.assertEqual(answer["numeric"]["residual"], 0)
        self.assertEqual(answer["numeric"]["independentMinimum"], -7)
        changed = page("x, y, 10", params="x, y",
                       calls="def ink(): paint(1, 2)\ndef sky(): paint(8, 9)\n")
        self.assertEqual(fact(changed)["comparison"], "present")
        self.assertFalse(select(report(pair), QUEUE)[0])
        self.assertTrue(select(report(changed), QUEUE)[0])

    def test_inconsistent_paired_history_and_numeric_fields_do_not_defer(self):
        pair = page("x, y, 10", params="x, y",
                    calls="def ink(): paint(1, 9)\ndef sky(): paint(8, 2)\n")
        data = report(pair, True)
        for field, value in (("ranges", [[-1, 8], [2, 9], [10, 10]]), ("parameter", [True, 10]),
                             ("minimumMargin", 1), ("independentMinimum", -8), ("residual", 15)):
            broken = deepcopy(data)
            broken["items"][0]["after"]["facts"][FACT]["numeric"][field] = value
            self.assertTrue(select(broken, QUEUE)[0])
        f = data["items"][0]["after"]["facts"][FACT]
        incoming = [n for n in f["nodes"] if n["kind"] == "incoming-parameter"]
        incoming[1]["edges"].reverse()
        self.assertTrue(select(data, QUEUE)[0])

    def test_multiple_roots_cross_return_and_declaration(self):
        helpers = "def offset(u):\n    base = 2*u\n    return base+1\n"
        result = fact(page("offset(x), 1, 2*x+2", helpers=helpers))
        self.assertEqual(result["numeric"]["residual"], 0)
        self.assertEqual(fact(page("0, 0, 0"))["comparison"], "absent")
        self.assertEqual(fact(page("0, 0"), model="index")["comparison"], "present")
        self.assertEqual(fact(page("x, 2*x+4"), model="storage", unit=2, extra=5)["numeric"]["minimumMargin"], -1)
        self.assertEqual(fact(page("x, 2*x+4"), model="storage", unit=2, extra=4)["comparison"], "absent")

    def test_rejections_keep_the_whole_tuple_unresolved(self):
        for args in ("x, 2, x*x", "x, 2", "x, 0x03, 12", "x, 2, other(x)",
                     "x, True, 9", "0, x, 32767+x-x", "x, 2, x/2", "x, 1, (y := 3)"):
            with self.subTest(args=args):
                answer = fact(page(args))
                self.assertFalse(answer["complete"])
                self.assertNotIn("numeric", answer)
                self.assertFalse(answer["nodes"])
                self.assertTrue(select(report(page(args)), QUEUE)[0])
        for opts in (dict(maxParameter=False), dict(model="other"), dict(minParameter=12),
                     dict(maxParameter=32768), dict(model="storage", unit=0, extra=1), dict(unit=1)):
            self.assertEqual(decide(page("x, x"), **opts)["reason"], "invalid_input")

    def test_varying_box_exhaustive_against_small_integer_grid(self):
        for a, b in ((-3, 2), (1, 4), (2, 2), (0, 0)):
            for count in (0, 1, 5):
                grid = range(a, b+1)
                values = [min(x+3, count+y, 2*x+y+6, x+3-count) for x in grid for y in grid]
                f = fact(page(f"x+3, {count}+y, 2*x+y+6", params="x, y"), minParameter=a, maxParameter=b)
                self.assertEqual(f["numeric"]["minimumMargin"], min(values))

    def test_review_privacy_and_corruption(self):
        case = page("x, 9321-x, 9321")
        for include in (False, True):
            data = report(case, include)
            self.assertEqual("9321" in json.dumps(data), include)
            self.assertNotIn(b"9321", context_json(data))
            self.assertFalse(select(data, QUEUE)[0])
            for key, value in (("roots", [0]), ("tests", []), ("tests", [[True, True, False, True]]),
                               ("callerCases", 2), ("axes", []), ("nodes", []), ("openParameters", 10)):
                broken = deepcopy(data)
                broken["items"][0]["after"]["facts"][FACT][key] = value
                self.assertTrue(select(broken, QUEUE)[0])
