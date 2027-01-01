"""Cross-version navigation must be unique and never a deferral."""
import json
from unittest import TestCase
from unittest.mock import patch

from jstring import review_anchors
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_plan import review_rules
from jstring.review_queue import select
from tests.test_review_contract import record


def build(rows,signature="paint(a,b,c,d)"):
    code = "def "+signature+":\n"
    items = []
    for entry in rows:
        expr = entry if isinstance(entry,str) else entry[0]+' + "'+entry[1]+'"'
        text = "draw("+expr+")"
        code += "    "+text+"\n"
        cap = record("a.py",code,expr)
        item = record("a.py",code,text)
        item["metaVariables"] = cap["metaVariables"]
        items.append(item)
    return {"a.py":code.encode()},items


def draw(old,new,*,scope="paint(a,b,c,d)",**options):
    before,left = build(old)
    after,right = build(new,scope)
    opts = dict(facts="syntax",captures="X",pair_by_anchor=True)
    return review(before,after,right,before_records=left,**dict(opts,**options))


LEFT = [("a","red"),("a","blue"),("a","gold")]
RIGHT = [("c","blue"),("b","red"),("a","gold")]


class CallAnchors(TestCase):
    def test_swapped_calls_and_one_unchanged_record(self):
        result = draw(LEFT,RIGHT)
        self.assertEqual(result["anchorPairing"],dict(paired=2,limited=False,edits="any"))
        items = result["items"]
        self.assertEqual([(i["before"]["line"],i["after"]["line"]) for i in items],[(3,2),(2,3),(4,4)])
        for item in items[:2]:
            self.assertEqual(item["status"],"changed")
            self.assertIn("structural-anchor",item["reasons"])
        plain = draw(LEFT,RIGHT,pair_by_anchor=False)
        self.assertNotIn("anchorPairing",plain)
        self.assertEqual(plain["summary"]["byStatus"]["unpaired"],4)

    def test_competing_signatures_and_explicit_atom_classes(self):
        red,blue = [("a","red"),("b","blue")],[("b","red"),("a","blue")]
        self.assertEqual(draw(red,blue)["anchorPairing"]["paired"],0)
        for kind,expected in (("identifier",[2,3]),("literal",[3,2])):
            batch = draw(red,blue,pair_by_anchor=kind)
            self.assertEqual([i["before"]["line"] for i in batch["items"]],expected)
            self.assertEqual(json.loads(context_json(batch))["anchorPairing"]["edits"],kind)
        # A repeated key still creates an alternative to the unique red key.
        r = draw([("a","red"),("a","blue")],[("b","red"),("a","green")])
        self.assertEqual(r["anchorPairing"]["paired"],0)

    def test_ambiguous_input_and_change_of_signature(self):
        for old,new in (([("a","red"),("b","red")],[("c","red"),("d","red")]),
                        ([("a","red"),("a","red")],[("b","red"),("d","blue")]),
                        (["a","b"],["c","d"]),
                        (["a + x()","b + y()"],["c + x()","d + y()"])):
            with self.subTest(rows=old):
                self.assertEqual(draw(old,new)["anchorPairing"]["paired"],0)
        self.assertEqual(draw(LEFT,RIGHT,scope="paint(a,b,c,d,z)")["anchorPairing"]["paired"],0)

    def test_a_new_leading_comment_does_not_change_a_declaration(self):
        from evaluation.quality.mixed_review_cases import cases
        for group,(old,head,left,right,plan) in cases().items():
            r = review_rules(old,head,right,before_records=left,plan=plan,pair_by_anchor="identifier")
            self.assertEqual(r["summary"]["byStatus"].get("unpaired",0),0,group)
            self.assertEqual(r["summary"]["byStatus"]["changed"],32 if group=="shared" else 12)

    def test_partial_index_never_suggests_a_link(self):
        for limit in ("_MAX_NODES","_MAX_BYTES","_MAX_SITES"):
            with patch.object(review_anchors,limit,1):
                result = draw(LEFT,RIGHT)
                self.assertEqual(result["anchorPairing"],dict(edits="any",paired=0,limited=True))
                self.assertEqual(result["summary"]["byStatus"]["unpaired"],4)
        with self.assertRaises(ValueError):
            review(None,*build(LEFT),captures="X",pair_by_anchor=True)
        with self.assertRaises(TypeError):
            draw(LEFT,RIGHT,pair_by_anchor="probably")

    def test_negative_fact_still_requires_review_in_both_entry_points(self):
        rule = dict(fact="argument_language",capture="X",queue="argument-language",
                    contract=dict(model="text",selection="argument",question="changes",
                                  entry="paint",inputMask=8))
        before,left = build(LEFT[:2])
        after,right = build(RIGHT[:2])
        batch = review_rules(before,after,right,before_records=left,plan={"paint":rule},pair_by_anchor=True)
        r = batch["groups"][0]["report"]
        self.assertEqual(r["anchorPairing"]["paired"],2)
        for item in r["items"]:
            for side in ("before","after"):
                self.assertEqual(item[side]["facts"][rule["fact"]]["comparison"],"absent")
        self.assertEqual(select(r,rule["queue"])[1]["selected"],2)
        direct = draw(LEFT[:2],RIGHT[:2],facts=rule["fact"],contract=rule["contract"])
        self.assertEqual(direct,r)
