"""Compare explicitly written names on the selected drawing board."""
from copy import deepcopy
import json
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_review_contract import record

FACT, QUEUE = "object_contract", "object-contract"
OPTIONS = dict(model="write-keys", index=0, allowedKeys=["rim", "fill"],
               keyInputs=[dict(index=0, values=["rim", "edge"]), dict(index=1, values=["fill", "tag"])],
               flow=dict(helpers="direct", booleanInputs=[2]))
PY = """def send(m, key):
    m[key] = 1
def paint(a, b, p):
    x = {}
    y = {}
    z = x
    if p:
        send(z, a)
    z = y
    send(z, b)
    show(x)
"""


def page(src, path="Board.py", options=OPTIONS):
    return review(None, {path: src.encode()}, [record(path, src, "show(x)")],
                  whole_match=True, facts=FACT, contract=options)


def fact(report):
    return report["items"][0]["after"]["facts"][FACT]


class WriteKeys(TestCase):
    def test_alias_helper_and_row_order(self):
        report = page(PY)
        f = fact(report)
        self.assertEqual(f["comparison"], "present")
        self.assertTrue(select(report, QUEUE)[0])
        self.assertEqual([len(r["events"]) for r in f["routes"]], [0, 1] * 4)
        i, j = f["witness"]
        self.assertEqual((i % 2, j % 2), (1, 1))
        self.assertNotEqual(i // 4, j // 4)
        keys = [r["events"][0]["key"] for r in f["routes"] if r["events"]]
        self.assertEqual([f["admitted"][k] for k in keys], [True, True, False, False])
        text = json.dumps(report) + context_json(report, queue=QUEUE).decode()
        for word in ('"rim"', '"fill"', '"edge"', '"tag"'):
            self.assertNotIn(word, text)

    def test_fixed_unrelated_initial_and_allowed_changes(self):
        for src, options in (
            (PY.replace("send(z, a)", 'send(z, "edge")'), OPTIONS),
            (PY.replace("z = x", "z = y"), OPTIONS),
            (PY.replace("x = {}", 'x = {"tag": 1}').replace("send(z, a)", 'send(z, "rim")'), OPTIONS),
            (PY, dict(OPTIONS, allowedKeys=["rim", "fill", "edge"])),
        ):
            report = page(src, options=options)
            self.assertEqual(fact(report)["comparison"], "absent")
            self.assertIsNone(fact(report)["witness"])
            self.assertFalse(select(report, QUEUE)[0])

    def test_rebinding_and_overwrites_on_reached_rows(self):
        src = ('function paint(a,b,p){let x={};let y={};x[a]=1;x=y;'
               'if(p){return;}y[b]=1;x["fill"]=1;show(x);}')
        f = fact(page(src, "Board.js"))
        self.assertEqual(f["comparison"], "present")
        self.assertEqual([r["reached"] for r in f["routes"]], [True, False] * 4)
        self.assertEqual([len(r["events"]) for r in f["routes"] if r["reached"]], [2] * 4)
        i, j = f["witness"]
        self.assertEqual((i % 2, j % 2), (0, 0))
        self.assertNotEqual(i // 2 % 2, j // 2 % 2)

    def test_unknown_and_invalid_roles(self):
        report = page(PY.replace("send(z, a)", "fog(z, a)"))
        self.assertEqual(fact(report)["comparison"], "unknown")
        self.assertTrue(select(report, QUEUE)[0])
        view = Inspector({"Board.py": PY})
        start = PY.encode().index(b"show(x)")
        for change in (dict(index=True), dict(allowedKeys=[2]), dict(keyInputs=[dict(index=0, values=[3])])):
            req = Request("Board.py", start, start + 7, FACT, dict(OPTIONS, **change))
            self.assertEqual(view.decide(req).reason.value, "invalid_input")

    def test_retagged_inconsistent_absence_stays_queued(self):
        original = page(PY.replace("send(z, a)", 'send(z, "rim")'))
        self.assertFalse(select(original, QUEUE)[0])
        for edit in (lambda f: f["routes"].pop(), lambda f: f.update(witness=[1, 5]),
                     lambda f: f["routes"][1]["events"][0].update(key=False),
                     lambda f: f["routes"][1]["events"][0].update(site={})):
            report = deepcopy(original)
            f = fact(report)
            edit(f)
            f["evidenceTag"] = digest({k: v for k, v in f.items() if k != "evidenceTag"})
            self.assertTrue(select(report, QUEUE)[0])

    def test_cross_file_return_alias_and_constant_write(self):
        src = ("from brush import color\ndef paint(a,b,p):\n"
               "    x = {}\n    y = color(x, a)\n    y['stamp'] = 2\n    show(x)\n")
        for key,expected in (("a","present"),("'stamp'","absent")):
            files = {"Board.py":src.encode(),"brush.py":(
                "def color(x,a):\n    x["+key+"] = 1\n    return x\n").encode()}
            report = review(None,files,[record("Board.py",src,"show(x)")],whole_match=True,
                            facts=FACT,contract=OPTIONS)
            result = fact(report)
            self.assertEqual(result["comparison"],expected,result.get("reasons"))
            self.assertEqual([e["site"]["file"] for e in result["routes"][0]["events"]],
                             ["brush.py","Board.py"])

    def test_different_write_sites_and_special_keys_abstain(self):
        src = ("def paint(a,b,p):\n    t = {}\n    u = {}\n"
               "    t[a] = 1\n    u[b] = 1\n    box = {'rim':t,'edge':u}\n"
               "    x = box[a]\n    show(x)\n")
        self.assertEqual(fact(page(src))["comparison"],"unknown")
        opts = dict(OPTIONS,keyInputs=[dict(index=0,values=["a","__proto__"])])
        bad = page("function paint(a,b,p){let x={};x[a]=1;show(x);}","Board.js",opts)
        self.assertTrue(select(bad,QUEUE)[0])
        self.assertEqual(fact(bad)["comparison"],"unknown")
