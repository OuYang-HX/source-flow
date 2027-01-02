"""Fixed local patterns are expanded at their own original read sites."""
from copy import deepcopy
import json
from unittest import TestCase

from jstring.review_context import context_json
from jstring.review_queue import select
from jstring.shape_schema import digest
from jstring.text_links import tag
from tests.test_word_flags import FACT, QUEUE, draw, result


PREFIX = 'a="in"\nkey=a+"k"\n'


class WordPatterns(TestCase):
    def test_copies_compound_patterns_and_receiver_tests(self):
        for expr in ('x==key','key==x','x=="in"+"k"','x.startswith(key) and len(x)==3',
                     'key in x and len(x)==3','x.endswith(key) and len(x)==3'):
            with self.subTest(expr=expr):
                report = draw(f'{PREFIX}paint(x if {expr} else "ink")')
                self.assertEqual(result(report)["comparison"],"absent",result(report).get("reasons"))
                self.assertFalse(select(report,QUEUE)[0])
                self.assertEqual(result(draw(f'{PREFIX}paint(x if {expr} else "red")'))["variableMasks"],[1])

    def test_every_reaching_definition_must_agree_for_a_fixed_pattern(self):
        body = 'key="ink"\nif day:\n    key="i"+"nk"\npaint(x if x==key else "ink")'
        report = draw(body)
        proof = next(t["pattern"] for t in result(report)["guards"]["tests"] if "pattern" in t)
        self.assertEqual(len(proof["copies"]),2)
        self.assertFalse(select(report,QUEUE)[0])
        for token in ("missing()","external","x"):
            unresolved = draw(body.replace('"i"+"nk"',token))
            self.assertEqual(result(unresolved)["comparison"],"unknown")
            self.assertTrue(select(unresolved,QUEUE)[0])

    def test_compared_before_or_after_overwrite(self):
        for order,mask in (('ok=x==key\nkey="red"',0),('key="red"\nok=x==key',1)):
            report = draw(f'{PREFIX}{order}\npaint(x if ok else "ink")')
            self.assertEqual(result(report)["variableMasks"],[mask])
            self.assertEqual(bool(select(report,QUEUE)[0]),bool(mask))

    def test_pattern_in_separate_helper_and_redacted_context(self):
        helper = ('def label(t:str)->str:\n    head="vio"\n    alias=head+"let"\n'
                  '    return t if t==alias else "violet"\n')
        fixed = draw('paint(label(x))',helper=helper)
        self.assertFalse(select(fixed,QUEUE)[0])
        report = draw('paint(label(x))',helper=helper.replace('"violet"','"blue"'))
        text = context_json(report,queue=QUEUE).decode()
        info = json.loads(text)["items"][0]["after"]["facts"][FACT]
        self.assertEqual(info["patternWrites"],[dict(file="art/captions.py",line=n) for n in (2,3)])
        self.assertNotIn("violet",json.dumps(result(report)))
        self.assertNotIn("violet",text)

    def test_malformed_copy_proof_cannot_clear_a_review(self):
        original = draw(f'{PREFIX}paint(x if x==key else "ink")')
        for edit in ("site","after","size","foreign","parts"):
            report = deepcopy(original)
            f = result(report)
            root = f["guards"]["tests"][0]["pattern"]
            branch = root["copies"][0]
            if edit=="site":
                root["site"] = f["site"]
            elif edit=="after":
                branch["write"] = root["site"]
            elif edit=="size":
                branch["value"]["parts"][1]["size"] = True
            elif edit=="foreign":
                branch["write"]["file"] = "ribbon.py"
            else:
                branch["value"]["parts"].reverse()
            f["identityTag"] = digest([f["proof"],f["guards"],f["roots"],f["policy"]])
            f["linkTag"] = tag(f)
            self.assertTrue(select(report,QUEUE)[0],edit)
