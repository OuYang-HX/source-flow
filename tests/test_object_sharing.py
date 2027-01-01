from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select

PATH = "Page.py"
FACT = "object_sharing"
RET = dict(origin="paints", selection="return")
ARG = dict(origin="paints", selection="argument", argument=1)
PREFIX = "def plan():\n    paints = [7, 4]\n    "


def mark(source, term):
    start = source.encode().index(term.encode())
    return dict(file=PATH, ruleId="draw", text=term,
                range=dict(byteOffset=dict(start=start, end=start+len(term.encode()))))


def ask(statements, term="return sheet", contract=RET):
    source = PREFIX + "\n    ".join(statements) + "\n"
    span = mark(source, term)["range"]["byteOffset"]
    item = Request(PATH, span["start"], span["end"], FACT, contract)
    return Inspector({PATH: source}).decide(item).to_dict()


def report(before, observed):
    def src(out):
        return (PREFIX + "row = [4]\n    sheet = [row, [7]]\n    sheet[1] = " + out
                + "\n    draw(2, sheet)\n")
    a, b = src(before), src(observed)
    return review({PATH: a.encode()}, {PATH: b.encode()}, [mark(b, "draw(2, sheet)")],
                  before_records=[mark(a, "draw(2, sheet)")], whole_match=True, facts=FACT, contract=ARG)


class Sharing(TestCase):
    def test_observe_before_call_with_a_suffix(self):
        for expr, expected in (("paints", "same"), ("[paints]", "nested"), ("[paints[0]]", "separate")):
            term = "hand(1, " + expr + ")"
            item = ask([term, "after = unknown(paints)"], term, ARG)
            self.assertEqual(item["answer"]["facts"][FACT]["relation"], expected)

    def test_closed_identity_cycles_and_overwrites(self):
        for end, expected in (("paints", "present"), ("sheet", "absent"), ("[3]", "absent")):
            item = ask(["paints[1] = paints", "sheet = [paints]", "alias = sheet",
                        "alias[0] = " + end, "return sheet"])
            self.assertEqual(item["answer"]["facts"][FACT]["comparison"], expected)
        item = ask(["sheet = [paints, [1]]", "paints = sheet[1]", "return sheet"])
        self.assertEqual(item["answer"]["facts"][FACT]["relation"], "nested")

    def test_unknown_and_invalid_are_distinct(self):
        for other in ("sheet = surrounding", "sheet = f(paints)", "sheet = [paints[3]]",
                      "sheet = [paints[-1]]", "sheet = paints[:]", "sheet = [*paints]",
                      "sheet = []", "if True: paints[0] = 1"):
            item = ask([other, "sheet[0] = paints[0]", "return sheet"])
            self.assertEqual(item["reason"], "unsupported", other)
        for contract in (dict(RET, argument=1), dict(RET, origin=""), dict(ARG, argument=True),
                         dict(ARG, argument=8), dict(RET, selection="name")):
            self.assertEqual(ask(["return sheet"], contract=contract)["reason"], "invalid_input")
        many = ["paints = [1]"] * 66
        self.assertEqual(ask([*many, "sheet = [1]", "return sheet"])["reason"], "exhausted")

    def test_queue_replays_children_and_checks_both_sides(self):
        for old, new, count in (("paints", "row", 1), ("row", "paints", 1), ("row", "[3]", 0)):
            data = report(old, new)
            self.assertEqual(len(select(data, "object-sharing")[0]), count)
        payload = report("row", "[3]")
        for edit in (lambda f: f.update(roots=[0, 0]), lambda f: f.update(objects=[]),
                     lambda f: f.update(shared=[0]), lambda f: f.update(selection="return"),
                     lambda f: f["objects"][0].update(slots=[0]),
                     lambda f: f["objects"][0].update(children=[True]),
                     lambda f: f["objects"].append(f["objects"][0]),
                     lambda f: f.update(origin=f["value"])):
            body = deepcopy(payload)
            edit(body["items"][0]["after"]["facts"][FACT])
            self.assertTrue(select(body, "object-sharing")[0])
        context = context_json(report("row", "paints"), queue="object-sharing")
        self.assertIn(b'"relation":"nested"', context)
        self.assertNotIn(b"paints", context)
