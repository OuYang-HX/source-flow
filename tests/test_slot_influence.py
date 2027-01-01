from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_queue import select
from tests.test_operand_joins import DRAW

FACT, QUEUE = "input_influence", "input-influence"
SAME = DRAW.replace("if y:", "if x > 0:").replace("pad[0] = 0", "pad[0] = z+0")
PATH = "palette.py"


def request(src, **kwargs):
    start = src.encode().rindex(b"draw(")
    end = src.encode().index(b"\n", start)
    opts = dict(model="arguments", mask=1, outputMask=1, storage="indexed")
    return Request(PATH, start, end, FACT, dict(opts, **kwargs))


def result(src, **kwargs):
    return Inspector({PATH: src}).decide(request(src, **kwargs)).to_dict()


def fact(src, **kwargs):
    return result(src, **kwargs)["answer"]["facts"][FACT]


class SlotInfluence(TestCase):
    def test_correlated_rows_and_witness(self):
        self.assertEqual(fact(SAME)["comparison"], "stable")
        for mask in (4, 6):
            f = fact(SAME, mask=mask)
            self.assertEqual((f["comparison"], f["rows"], f["reached"]), ("changes", 8, 8))
            a, b = f["changeWitness"]
            self.assertNotEqual(a & 1, b & 1)
        alt = SAME.replace("z+0", "z+1")
        self.assertEqual(fact(alt)["comparison"], "changes")
        joint = SAME.replace("draw(pad[0])", "draw(pad[0],x)")
        for outputs in (2, 3):
            self.assertEqual(fact(joint, outputMask=outputs)["comparison"], "changes")
        self.assertEqual(fact(joint)["comparison"], "stable")

    def test_closed_operations_and_guarded_arrival(self):
        for bad in (SAME.replace("z+0", "z/1"), SAME.replace("z+0", "z + 32767"),
                    SAME.replace("    draw", "    if y: return\n    draw"),
                    SAME.replace("    draw", "    if y: draw"), SAME.replace("b[0]", "b[x]")):
            self.assertEqual(fact(bad)["comparison"], "unknown", bad)
        self.assertEqual(fact(SAME, outputMask=2)["comparison"], "unknown")
        self.assertEqual(result(SAME, mask=True)["reason"], "invalid_input")
        self.assertEqual(result(SAME, outputMask=0)["reason"], "invalid_input")

    def test_reading_a_dictionary_and_ordinary_arithmetic(self):
        src = SAME.replace("[x, z]", "{'fill': x}").replace("[0]", "['fill']")
        self.assertEqual(fact(src, storage="fields")["comparison"], "stable")
        plain = "def sketch(x,y):\n    draw((x - x) + y)\n"
        q = replace(request(plain), contract=dict(model="arguments", mask=1, outputMask=1))
        view = Inspector({PATH: plain})
        self.assertEqual(view.decide(q).answer["facts"][FACT]["comparison"], "stable")
        batch = [q, replace(q, contract=dict(q.contract, mask=2)), q]
        self.assertEqual([d.to_dict() for d in view.decide_many(batch)], [view.decide(r).to_dict() for r in batch])

    def test_queue_requires_verified_scope_and_roles(self):
        q = request(SAME)
        point = dict(file=PATH, ruleId="shape", text=SAME[q.start:q.end],
                     range=dict(byteOffset=dict(start=q.start, end=q.end)))
        page = review(None, {PATH: SAME.encode()}, [point], whole_match=True, facts=FACT, contract=q.contract)
        self.assertFalse(select(page, QUEUE)[0])
        for change in (lambda f: f.pop("domain"), lambda f: f.update(outputMask=True),
                       lambda f: f.update(evidence=[e for e in f["evidence"] if e["role"] != "observed argument"])):
            other = deepcopy(page)
            change(other["items"][0]["after"]["facts"][FACT])
            self.assertTrue(select(other, QUEUE)[0])
