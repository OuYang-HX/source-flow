"""Presence witnesses, conservative review and isolated call identities."""
from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_review_contract import record


FACT, QUEUE, PATH = "optional_value", "optional-value", "canvas.py"
OPTIONS = dict(provider="chooseBrush", argument=0)
SELECTED = "paintLine(brush)"
SOURCE = """def draw():
    brush = chooseBrush()
    alias = brush
    if alias is None:
        return
    paintLine(brush)
"""


def ask(src=SOURCE, call=SELECTED, **options):
    start = src.encode().rindex(call.encode())
    req = Request(PATH, start, start + len(call), FACT, dict(OPTIONS, **options))
    return Inspector({PATH:src}).decide(req).to_dict()


def paired(a, b, contract=OPTIONS):
    return review({PATH:a.encode()}, {PATH:b.encode()}, [record(PATH,b,SELECTED)],
                  before_records=[record(PATH,a,SELECTED)], facts=FACT, contract=contract,
                  whole_match=True)


class OptionalValue(TestCase):
    def test_selected_argument_and_explicit_empty_value(self):
        call = "paintLine(None, brush, chooseBrush())"
        src = SOURCE.replace(SELECTED, call)
        for i, rows, origins in ((0,[1,3],[-1,-1]), (1,[],[0,0]), (2,[1],[1,1])):
            f = ask(src, call, argument=i)["answer"]["facts"][FACT]
            self.assertEqual(f["reachedRows"], [1,3])
            self.assertEqual(f["missingRows"], rows)
            self.assertEqual(f["selectedOrigins"], origins)

    def test_rebinding_and_nested_guards(self):
        src = """def draw():
    brush = chooseBrush()
    other = chooseBrush()
    if brush is None:
        brush = other
    if not (brush is None or other is None):
        paintLine(brush)
        unrelated()
"""
        f = ask(src)["answer"]["facts"][FACT]
        self.assertEqual((f["reachedRows"], f["selectedOrigins"], f["missingRows"]), ([2,3],[1,0],[]))
        src = src.replace("brush = other", "brush = chooseBrush()")
        self.assertEqual(ask(src)["answer"]["facts"][FACT]["reachedRows"], [3,6,7])

    def test_unknown_code_and_shadowing(self):
        for src in (SOURCE.replace("alias = brush", "alias = wash(brush)"),
                    SOURCE + "    chooseBrush = tint\n", SOURCE + "    paintLine = tint\n",
                    "def chooseBrush():\n    return None\n" + SOURCE,
                    SOURCE.replace("alias is None", "alias == None"),
                    SOURCE.replace("alias = brush", "brush, alias = pair()"),
                    SOURCE.replace("chooseBrush()", "chooseBrush(brush)"),
                    SOURCE.replace(SELECTED, "return " + SELECTED)):
            self.assertEqual(ask(src)["reason"], "unsupported", src)
        self.assertEqual(ask(call="brush")["reason"], "unsupported")
        self.assertEqual(ask(argument=1)["reason"], "unsupported")

    def test_invalid_and_exhausted(self):
        for options in (dict(argument=True), dict(argument=-1), dict(argument=8), dict(provider=""),
                        dict(provider="canvas.choose"), dict(provider=8), dict(unknown=True)):
            self.assertEqual(ask(**options)["reason"], "invalid_input")
        src = SOURCE.replace("    alias", "".join("    brush = chooseBrush()\n" for _ in range(8)) + "    alias")
        self.assertEqual(ask(src)["reason"], "exhausted")

    def test_review_requires_both_sides_and_redacts_names(self):
        changed = SOURCE.replace("alias = brush", "alias = chooseBrush()")
        for before, after in ((SOURCE, changed), (changed, SOURCE)):
            report = paired(before, after)
            self.assertTrue(select(report,QUEUE)[0])
            rendered = context_json(report,queue=QUEUE)
            self.assertIn(b'"missingCount":1', rendered)
            self.assertIn(b'"witnessRow":2', rendered)
            for term in (b"chooseBrush", b"paintLine", b"alias", b"program"):
                self.assertNotIn(term, rendered)
        self.assertTrue(select(paired(SOURCE, SOURCE.replace("alias = brush", "alias = ink()")),QUEUE)[0])

    def test_review_replays_program_and_origins(self):
        base = paired(SOURCE, SOURCE.replace("alias", "spare"))
        self.assertFalse(select(base,QUEUE)[0])
        for edit in (lambda f:f.update(reachedRows=[]), lambda f:f.update(missingCount=False),
                     lambda f:f["selectedOrigins"].clear(), lambda f:f["providerSites"].clear(),
                     lambda f:f["program"][2]["test"].update(op="some"),
                     lambda f:f["program"][2]["yes"].clear(), lambda f:f["program"][1].update(slot=True),
                     lambda f:f["program"][1]["value"].update(slot=1),
                     lambda f:f["program"][0]["value"].update(source=True),
                     lambda f:f["program"][-1]["values"][0].update(site=f["scope"]),
                     lambda f:f.update(argument=1), lambda f:f.update(provider="other")):
            report = deepcopy(base)
            f = report["items"][0]["after"]["facts"][FACT]
            edit(f)
            f["evidenceTag"] = digest({k:v for k,v in f.items() if k!="evidenceTag"})
            self.assertTrue(select(report,QUEUE)[0])
