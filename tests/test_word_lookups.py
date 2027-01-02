"""The chosen comparison pattern and the tested caption share one path."""
from copy import deepcopy
import json
from unittest import TestCase

from jstring.review_context import context_json
from jstring.review_queue import select
from jstring.shape_schema import digest
from jstring.text_links import tag
from tests.test_word_flags import BOARD,FACT,QUEUE,draw,result


PREFIX = 'key="sky" if day else "ink"\n'


class WordLookups(TestCase):
    def test_equal_prefix_suffix_contains_and_ordered_reversal(self):
        for expr in ("x==key","key==x","x.startswith(key) and len(x)==3",
                     "x.endswith(key) and len(x)==3","key in x and len(x)==3"):
            for guard,mask in (("day",3),("not day",0)):
                with self.subTest(expr=expr,guard=guard):
                    r = draw(f'{PREFIX}paint(x if {expr} and {guard} else "ink")')
                    f = result(r)
                    self.assertEqual(f["comparison"],"present" if mask else "absent",f.get("reasons"))
                    self.assertEqual(f["variableMasks"],[mask])
                    self.assertEqual(bool(select(r,QUEUE)[0]),bool(mask))

    def test_conditional_inside_another_condition(self):
        r = draw('paint(x if x==("sky" if day else "ink") and not day else "ink")')
        self.assertEqual(result(r)["comparison"],"absent",result(r).get("reasons"))
        self.assertFalse(select(r,QUEUE)[0])

    def test_candidate_product_preserves_the_original_choice(self):
        # A Cartesian product would admit both "inve" and "wak". Neither
        # expansion can reach the comparison under one setting of day.
        for body in ('key=("wa" if day else "in")+("ve" if day else "k")',
                     'key="ink"\nif day:\n    key="wave"'):
            r = draw(f'{body}\npaint("blue" if x==key and x=="wak" else "ink")')
            f = result(r)
            if "if day else" in body:
                # The full four-word construction costs more than eight
                # primitive tests and must not silently drop candidates.
                self.assertEqual(f["status"],"exhausted")
                self.assertTrue(select(r,QUEUE)[0])
            else:
                self.assertEqual(f["comparison"],"absent")
                self.assertFalse(select(r,QUEUE)[0])
        r = draw('key=("s" if day else "i")+"nk"\npaint(x if x==key and not day else "ink")')
        self.assertFalse(select(r,QUEUE)[0])

    def test_inactive_comparison_and_overwrite(self):
        body = 'key="ink"\nif day:\n    key="sky"\nif not day:\n    if x==key:\n        paint(x)'
        self.assertFalse(select(draw(body),QUEUE)[0])
        r = draw(PREFIX+'if day:\n    key="ink"\npaint(x if x==key else "ink")')
        self.assertFalse(select(r,QUEUE)[0])

    def test_helper_and_context_without_raw_words(self):
        method = ('def label(t:bool,u:str)->str:\n    k="sky" if t else "ink"\n'
                  '    return u if u==k and not t else "ink"\n')
        self.assertFalse(select(draw('paint(label(day,x))',helper=method),QUEUE)[0])
        r = draw(PREFIX+'paint(x if x==key else "ink")')
        payload = context_json(r,queue=QUEUE)
        info = json.loads(payload)["items"][0]["after"]["facts"][FACT]
        self.assertEqual(info["patternChoices"],[dict(file=BOARD,line=4,count=2)])
        self.assertNotIn(b'"sky"',payload)

    def test_missing_selector_evidence_and_inconsistent_groups_remain_queued(self):
        original = draw(PREFIX+'paint(x if x==key and not day else "ink")')
        self.assertFalse(select(original,QUEUE)[0])
        for edit in ("size","sequence","node","missing","count"):
            r = deepcopy(original)
            f = result(r)
            parts = [t for t in f["guards"]["tests"] if "lookup" in t]
            if edit=="size":
                parts[1]["size"] += 1
            elif edit=="sequence":
                parts[1]["lookup"][0] = True
            elif edit=="node":
                parts[2]["node"] = parts[1]["node"]
            elif edit=="missing":
                del parts[0]["lookup"]
            else:
                next(s["flow"]["expressions"] for s in f["guards"]["routes"]
                     if s["flow"].get("expressions"))[0]["count"] = 0
            f["identityTag"] = digest([f["proof"],f["guards"],f["roots"],f["policy"]])
            f["linkTag"] = tag(f)
            self.assertTrue(select(r,QUEUE)[0],edit)
