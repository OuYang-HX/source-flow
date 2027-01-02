"""Identity, repeated entries and source proof for direct local accesses."""
from copy import deepcopy
import json
from unittest import TestCase

from jstring.local_scope import _tag
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from tests.test_review_contract import record


FACT,QUEUE = "local_scope","local-scope"


def page(body,statement="let shade=1;",*,prop="narrower",binding=False):
    path = "sheet.js"
    src = "function draw(x){\n"+body+"\n}"
    text = "shade" if binding else statement
    hit = record(path,src,text)
    options = dict(property=prop,selection="binding" if binding else "declaration")
    return review(None,{path:src.encode()},[hit],whole_match=True,facts=FACT,contract=options)


def result(report):
    return report["items"][0]["after"]["facts"][FACT]


class LocalScope(TestCase):
    def test_minimal_block_and_read_modify_write(self):
        code = 'let shade=1;\nif(x){\n  if(x>2){\n    shade+=2;\n    drawLine(shade);\n  }\n}'
        r = page(code,binding=True)
        f = result(r)
        self.assertEqual((f["scopeStatus"],f["depth"],f["reads"],f["writes"]),("narrower",2,2,1))
        self.assertEqual((f["region"]["line"],f["first"]["line"],f["last"]["line"]),(4,5,6))
        info = json.loads(context_json(r,queue=QUEUE))["items"][0]["after"]["facts"][FACT]
        self.assertEqual((info["definitionLine"],info["regionLine"]),(2,4))
        self.assertTrue(select(r,QUEUE)[0])

    def test_writes_and_tests_can_require_the_original_scope(self):
        for body in ("shade=2; if(x){show(shade);}",
                     "if(shade==1){show(shade);}",
                     "if(x){show(shade);}else{paint(shade);}"):
            r = page("let shade=1; "+body)
            self.assertEqual(result(r)["scopeStatus"],"current",result(r).get("reasons"))
            self.assertFalse(select(r,QUEUE)[0])

    def test_shadowed_name_is_a_different_binding(self):
        r = page("let shade=1; if(x){let shade=2; show(shade);} else {print(shade);}")
        self.assertEqual((result(r)["scopeStatus"],result(r)["reads"]),("narrower",1))

    def test_repeated_entry_must_not_reset_an_accumulator(self):
        code = "let shade=1; while(x>shade){shade++; paint(shade);}"
        self.assertEqual(result(page(code))["scopeStatus"],"current")
        code = "let shade=1; while(x){shade++; paint(shade);}"
        r = page(code)
        self.assertEqual(result(r)["comparison"],"unknown")
        self.assertTrue(select(r,QUEUE)[0])
        self.assertEqual(result(page(code,prop="confined"))["scopeStatus"],"confined")
        outer = page("let shade=1; if(x){while(x){shade++; paint(shade);}}")
        self.assertEqual((result(outer)["scopeStatus"],result(outer)["depth"]),("narrower",1))

    def test_unknown_initializer_no_read_closure_and_hoisting(self):
        for stmt,tail in (("const shade=load();","if(x){show(shade);}"),
                          ("let shade=1;","shade=2;"),("let shade=1;","return ()=>shade;"),
                          ("var shade=1;","if(x){show(shade);}"),("let shade=1,y=2;","paint(shade);")):
            r = page(stmt+" "+tail,stmt)
            self.assertEqual(result(r)["comparison"],"unknown")
            self.assertTrue(select(r,QUEUE)[0])

    def test_replay_checks_membership_order_and_read_count(self):
        original = page("let shade=1; if(x){show(shade);} print(shade);")
        self.assertFalse(select(original,QUEUE)[0])
        for edit in ("count","order","parent","membership","span"):
            r = deepcopy(original)
            f = result(r)
            if edit=="count":
                f["reads"] = 9
            elif edit=="order":
                f["accesses"].reverse()
            elif edit=="parent":
                f["blocks"][1]["parent"] = 1
            elif edit=="membership":
                f["accesses"][0]["block"] = 0
            else:
                f["accesses"][0]["site"] = f["definition"]
            f["scopeTag"] = _tag(f)
            self.assertTrue(select(r,QUEUE)[0],edit)
