"""A structural origin need not change membership. Shared writes keep input correlation."""
from copy import deepcopy
from unittest import TestCase

from jstring.review_queue import select
from tests import test_argument_transfer as fields
from tests.test_argument_language import BASE, FACT, QUEUE, decision, report
from tests.test_accumulator_writes import HEADER

OPTIONS = dict(BASE,storage="accumulators",writes="local")
SRC = HEADER+"""def paint(x,y):
    a = []
    b = a
    swap(a, b, x, x)
    draw("".join(a))
"""
JOIN = '"".join(a)'


class WriterWords(TestCase):
    def test_repeated_variable_and_independent_variable(self):
        result = report(SRC,JOIN,OPTIONS)
        f = result["items"][0]["after"]["facts"][FACT]
        self.assertEqual(f["status"],"solved",f.get("reasons"))
        self.assertEqual(f["outcomes"],["never"])
        self.assertFalse(select(result,QUEUE)[0])
        two = report(SRC.replace("x, x)","x, y)"),JOIN,OPTIONS)
        self.assertEqual(two["items"][0]["after"]["facts"][FACT]["outcomes"],["mixed"])
        self.assertTrue(select(two,QUEUE)[0])
        self.assertEqual(decision(SRC,JOIN,dict(BASE,writes="local")).reason.value,"invalid_input")

    def test_exact_text_and_projected_transfer(self):
        exact = dict(OPTIONS,model="text",question="changes",entry="paint",inputMask=1)
        for key in ("initial","accepting","alphabet","transitions"):
            exact.pop(key)
        self.assertTrue(select(report(SRC,JOIN,exact),QUEUE)[0])
        text = SRC.replace('draw("".join(a))','label = "".join(a)\n    draw("paper", label)')
        opts = dict(fields.RULE,writes="local",storage="accumulators")
        hit = 'draw("paper", label)'
        self.assertTrue(select(fields.report(text,hit,opts),fields.QUEUE)[0])
        silent = fields.report(text,hit,dict(opts,inputMask=2))
        f = fields.result(silent)
        self.assertEqual(f["status"],"solved",f.get("reasons"))
        self.assertFalse(select(silent,fields.QUEUE)[0])

    def test_unverifiable_trace_and_unknown_helper_are_retained(self):
        base = report(SRC,JOIN,OPTIONS)
        for change in ("path","assumptions","writes"):
            row = deepcopy(base)
            f = row["items"][0]["after"]["facts"][FACT]
            if change=="path":
                f["nodes"][0]["storageEvents"][-1]["path"].pop()
            else:
                f.pop(change)
            self.assertTrue(select(row,QUEUE)[0])
        unknown = report(SRC.replace("alias.append(value)","opaque(alias)"),JOIN,OPTIONS)
        self.assertTrue(select(unknown,QUEUE)[0])
        self.assertFalse(unknown["items"][0]["after"]["facts"][FACT]["complete"])
