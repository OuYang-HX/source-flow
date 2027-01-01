"""Static effects of local writer calls and the exact point at which text was saved."""
from copy import deepcopy
import json
from unittest import TestCase
from unittest.mock import patch

from jstring import accumulator_writes
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from tests.test_accumulator_origins import FACT, LOCAL, NAME, QUERY, SITE, ask, graph
from tests.test_review_contract import record

OPTS = dict(QUERY,writes="local")
SINGLE = dict(LOCAL,writes="local")
QUEUE = "argument-agreement"
HEADER = """def fill(dst, value):
    alias = dst
    alias.append(value)
def swap(left, right, first, second):
    fill(right, first)
    fill(left, second)
"""
SRC = HEADER+"""def picture(tint):
    b = []
    a = b
    swap(a, b, "bronze", tint)
    draw("".join(b))
"""


def report(src=SRC):
    return review(None,{NAME:src.encode()},[record(NAME,src,SITE)],facts=FACT,
                  captures="X",contract=dict(OPTS))


class CaptionWriters(TestCase):
    def test_same_destination_twice_respects_callee_order(self):
        self.assertEqual(ask(SRC).reason.value,"unsupported")
        f = ask(SRC,opts=SINGLE).answer["facts"][FACT]
        self.assertEqual(f["comparison"],"parameter-component",f["reasons"])
        head = f["nodes"][0]
        writes = head["storageEvents"][-2:]
        self.assertEqual([(w["identity"],len(w["path"])) for w in writes],[(0,2),(0,2)])
        self.assertEqual([f["nodes"][e["to"]]["kind"] for e in head["edges"]],["literal","read"])
        self.assertEqual([w["path"][0]["operation"]["line"] for w in writes],[5,6])
        self.assertTrue(select(report(),QUEUE)[0])

    def test_target_reassigned_snapshot_and_independent_actuals(self):
        src = SRC.replace("a = b","a = []")
        self.assertFalse(select(report(src),QUEUE)[0])
        old = src.replace("    draw", '    saved = "".join(a)\n    fill(b, saved)\n    draw')
        self.assertTrue(select(report(old),QUEUE)[0])
        early = old.replace('    saved = "".join(a)\n','').replace('    swap(a','    saved = "".join(a)\n    swap(a')
        self.assertFalse(select(report(early),QUEUE)[0])

    def test_scalar_terms_from_a_helper_and_open_or_closed_caller(self):
        src = SRC.replace("alias.append(value)",'tag = "leaf-" + value\n    alias.append(tag)')
        open_report = report(src)
        self.assertEqual(graph(open_report)["agreement"]["comparison"],"input")
        closed = report(src+'def board():\n    picture("dune")\n')
        self.assertEqual(graph(closed)["agreement"]["comparison"],"uniform")
        self.assertFalse(select(closed,QUEUE)[0])
        for term in ("leaf-","bronze","dune","tint","swap"):
            self.assertNotIn(term,json.dumps(closed))
            self.assertNotIn(term,context_json(open_report).decode())

    def test_one_summary_for_distinct_calls(self):
        src = SRC.replace("    draw",'    fill(b, "paint")\n    fill(a, "gold")\n    draw')
        with patch.object(accumulator_writes,"_body",wraps=accumulator_writes._body) as body:
            f = ask(src,opts=SINGLE).answer["facts"][FACT]
            self.assertEqual((f["complete"],body.call_count),(True,2))
        self.assertEqual(len(f["nodes"][0]["edges"]),4)

    def test_unsupported_operations_and_limits_leave_no_partial_graph(self):
        for statement in ("alias.extend(value)","leak(alias)","alias.append(mix(value))",
                          "alias.append(dst)","alias = dst","return alias","fill(dst, value)"):
            src = SRC.replace("alias.append(value)",statement)
            f = graph(report(src))
            self.assertEqual((f["status"],f["nodes"]),("unsupported",[]),statement)
        for before,after in (("alias.append(value)","\n    ".join(["alias.append(value)"]*33)),
                             ("    draw","    fill(b, tint)\n"*33+"    draw")):
            f = graph(report(SRC.replace(before,after)))
            self.assertEqual((f["status"],f["nodes"]),("exhausted",[]))
        invalid = dict(SINGLE)
        invalid.pop("storage")
        self.assertEqual(ask(SRC,opts=invalid).reason.value,"invalid_input")

    def test_narrow_opt_in_and_evidence_tampering(self):
        base = report(SRC.replace("a = b","a = []"))
        self.assertFalse(select(base,QUEUE)[0])
        for edit in (lambda f,r,w:f.pop("writes"),
                     lambda f,r,w:r.pop("storageTag"),
                     lambda f,r,w:w["path"].pop(),
                     lambda f,r,w:w["path"][0].update(operation=None),
                     lambda f,r,w:w.update(identity=True),
                     lambda f,r,w:w.update(count=0)):
            modified = deepcopy(base)
            f = graph(modified)
            r = f["nodes"][0]
            edit(f,r,r["storageEvents"][-1])
            self.assertTrue(select(modified,QUEUE)[0])
