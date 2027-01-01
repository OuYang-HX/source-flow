"""Keep fields and guards coupled when the observer follows an earlier caller."""
from copy import deepcopy
from unittest import TestCase

from jstring.review_queue import select
from tests import test_argument_transfer as transfer
from tests import test_argument_language as words
from tests.test_word_conditions import result
from tests.test_word_identity import RAW


class LengthRoutes(TestCase):
    def test_where_and_local_tests_share_a_single_value(self):
        src = "def paint(x):\n    if len(x) < 5:\n        draw(x, x)\n"
        opts = dict(transfer.RULE, conditions="lengths")
        for op,hit in (("<",False),("<=",True),("!=",False),("==",True)):
            page = transfer.report(src.replace("<",op),"draw(x, x)",opts)
            f = transfer.result(page)
            self.assertEqual(f.get("admitted"),[hit],f.get("reasons"))
            self.assertEqual(f["transferred"],[hit])
            self.assertEqual(bool(select(page,transfer.QUEUE)[0]),hit)
        page = transfer.report(src,"draw(x, x)",opts)
        transfer.result(page)["lengthUnit"] = "utf8"
        self.assertTrue(select(page,transfer.QUEUE)[0])

    def test_combined_entry_word_with_non_ascii_constant(self):
        src = ('def line(a):\n    if len(a) == 1:\n        draw(a)\n'
               'def paint(x):\n    line("雪" + x)\n')
        contract = dict(RAW,conditions="lengths")
        page = words.report(src,"draw(a)",contract)
        self.assertEqual(result(page)["cardinality"],[1])
        self.assertFalse(select(page,words.QUEUE)[0])
        changed = words.report(src.replace("== 1","== 2"),"draw(a)",contract)
        self.assertEqual(result(changed)["cardinality"],[2])
        damaged = deepcopy(page)
        f = result(damaged)
        f["proof"]["generators"][0][1] = 1
        self.assertTrue(select(damaged,words.QUEUE)[0])

    def test_relationship_with_a_guard_on_a_repeated_slot(self):
        src = ('def line(a):\n    if len(a) == 2:\n        draw(a)\n'
               'def paint(x):\n    line(x+x)\n')
        opts = dict(RAW,conditions="lengths",letters="a")
        for threshold,expected in ((2,"absent"),(3,"unknown"),(0,"absent")):
            page = words.report(src.replace("== 2",f"== {threshold}"),"draw(a)",opts)
            self.assertEqual(result(page)["comparison"],expected)
            self.assertEqual(bool(select(page,words.QUEUE)[0]),expected!="absent")

    def test_unrestricted_width_classes_are_not_one_representative_each(self):
        opts = dict(RAW,conditions="lengths")
        opts.pop("letters",None)
        for file,src in [
            ("Sketch.java","class Sketch { static void paint(String x){ if(x.length()==2){draw(x);} } }"),
            ("pad.js","function paint(x) { if (x.length===2) { draw(x); } }"),
            ("pad.go","package canvas\nfunc paint(x string) { if len(x)==3 { draw(x) } }\n")]:
            page = words.report(src,"draw(x)",opts,file)
            self.assertEqual(result(page)["cardinality"],[2])
            self.assertTrue(select(page,words.QUEUE)[0])
