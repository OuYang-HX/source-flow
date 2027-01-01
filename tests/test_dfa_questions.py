"""One bounded text partition can answer several independent observations."""
from copy import deepcopy
import json
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, return_text
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from tests.test_review_contract import record
from tests.test_text_structure import FILE, FACT, query, sheet


def table():
    # Odd number of blue beads. The other beads leave the state unchanged.
    return dict(model="dfa", alphabet="蓝", initial=0, accepting="01", transitions=[[1,0],[0,1]])


def influence():
    return dict(table(), model="structure", check="dfa", mask=1)


class FiniteDrawingQuery(TestCase):
    def test_input_changes_and_acceptance_are_distinct(self):
        for first, second, meets, effect in (
                ("蓝墨", "蓝青", [0,1], "stable"), ("蓝蓝", "青", [], "stable"),
                ("蓝", "蓝蓝", [0], "changes"), ("青", "蓝", [1], "changes")):
            src = sheet(first,second)
            options = table()
            other = dict(options,accepting="10")
            asks = [query(src,options), query(src, influence(), "input_influence"), query(src,other)]
            with patch.object(return_text,"describe",wraps=return_text.describe) as traced:
                rows = Inspector({FILE:src}).decide_many(asks)
            self.assertEqual(traced.call_count,1)
            left, change, inverse = [row.to_dict()["answer"]["facts"][q.fact] for q,row in zip(asks,rows)]
            self.assertEqual(left["matching"],meets)
            self.assertEqual(inverse["other"],meets)
            self.assertEqual(change["comparison"],effect)
            self.assertEqual(change["changeWitness"],[0,1] if effect=="changes" else None)
            self.assertEqual(change["syntax"],options)
            left["syntax"]["transitions"][0][0]=0
            self.assertEqual((options,change["syntax"]),(table(),table()))

    def test_iterator_cannot_change_later_rows_or_proof(self):
        src = sheet("盒","蓝蓝")
        for fact, spec in ((FACT,table()), ("input_influence",influence())):
            original = deepcopy(spec)
            def incoming():
                spec["transitions"][1][0] = 1
                yield record(FILE,src,"y")
            report = review(None,{FILE:src.encode()},incoming(),captures="X",facts=fact,
                            contract=dict(spec,helpers="locals",transforms="literal"))
            f = report["items"][0]["after"]["facts"][fact]
            self.assertEqual(f["syntax"]["transitions"],original["transitions"])
            queue = fact.replace("_","-")
            self.assertFalse(select(report,queue)[0])
            page = context_json(report,queue=queue)
            self.assertEqual(json.loads(page)["queue"]["deferred"],1)
            self.assertNotIn(b"transitions",page)
            f["syntax"]["transitions"][0][0]=True
            self.assertTrue(select(report,queue)[0])

    def test_invalid_config_and_unsupported_value(self):
        src = sheet("木","竹")
        for name,spec in ((FACT,table()),("input_influence",influence())):
            view = Inspector({FILE:src})
            spec["transitions"][0][0]=False
            self.assertEqual(view.decide(query(src,spec,name)).reason.value,"invalid_input")
            with self.assertRaises(ValueError):
                review(None,{FILE:src.encode()},[],captures="X",facts=name,contract=spec)
        src = src.replace('x = "竹"','x = outside()')
        for name,spec in ((FACT,table()),("input_influence",influence())):
            report = review(None,{FILE:src.encode()},[record(FILE,src,"y")],captures="X",facts=name,contract=spec)
            self.assertTrue(select(report,name.replace("_","-"))[0])
