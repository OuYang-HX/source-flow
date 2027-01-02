"""Paired word variation at an observation, with no named entry."""
from copy import deepcopy
from itertools import product
import json
from unittest import TestCase

from jstring.review_context import context_json
from jstring.text_links import tag
from tests.test_argument_language import QUEUE, decision, report, select
from tests.test_joint_words import SWAP
from tests.test_word_conditions import page, result


OPEN = dict(inputs="open",linkage="snapshot",selection="sequence",model="text",question="changes")
GUARD = dict(OPEN,conditions="local",identity="joint",letters="ab")


class OpenWords(TestCase):
    def test_each_nonempty_subset_of_two_by_two(self):
        # Enumerate independent pairs rather than using a transfer function from the solver.
        universe = list(product("ab",repeat=2))
        for mask in range(1,16):
            subset = [v for i,v in enumerate(universe) if mask & (1<<i)]
            expr = " or ".join(f'(x=="{x}" and y=="{y}")' for x,y in subset)
            report0 = page(expr,"draw(x,y)",options=GUARD)
            f = result(report0)
            changed = len(subset)>1
            independent = sum(1<<i for i in (0,1)
                              if any(u[i]!=v[i] and u[1-i]==v[1-i] for u,v in product(subset,repeat=2)))
            with self.subTest(mask=mask):
                self.assertEqual(f["comparison"],"present" if changed else "absent",f.get("reasons"))
                self.assertEqual(f["variableMasks"],[independent])
                self.assertEqual(f["jointOnly"],[changed and not independent])
                self.assertEqual(bool(select(report0,QUEUE)[0]),changed)

    def test_joint_differences_may_cancel_in_concatenation(self):
        same = page(SWAP,"draw(x,y)",options=GUARD)
        changed = page(SWAP,'draw(x,"b",y)',options=GUARD)
        self.assertEqual(result(same)["cardinality"],[1])
        self.assertEqual(result(changed)["jointOnly"],[True])
        self.assertFalse(select(same,QUEUE)[0])
        self.assertTrue(select(changed,QUEUE)[0])

    def test_guard_variable_does_not_become_a_value_origin(self):
        options = dict(GUARD,guardInputs="parameters")
        check = page('x=="a" or x=="b"',"draw(y,y)",options=options)
        f = result(check)
        self.assertEqual([row["index"] for row in f["origins"]],[1,0])
        self.assertEqual((f["dataMasks"],f["guardMasks"],f["variableMasks"]),([1],[2],[1]))
        detail = json.loads(context_json(check,queue=QUEUE))
        self.assertIn("origins",json.dumps(detail))

    def test_fixed_callers_are_not_pooled_with_open_callers(self):
        text = ('def art(x):\n    emit(x,x)\n'
                'def one():\n    art("blue")\n'
                'def two(item):\n    art(item)\n'
                'def three(tint):\n    art(tint)\n')
        f = result(report(text,"emit(x,x)",OPEN))
        self.assertEqual((f["callerCases"],f["openParameters"]),(3,2))
        self.assertEqual(f["variableMasks"],[0,1,2])
        self.assertEqual([o["site"]["line"] for o in f["origins"]],[5,7])

    def test_compact_queue_replays_independent_masks_and_origins(self):
        base = page('x=="a" and y=="b"',"draw(x,y)",options=GUARD)
        self.assertFalse(select(base,QUEUE)[0])
        for key,val in (("origins",[]),("jointOnly",[True]),("variableMasks",[3]),
                        ("variableMasks",[False]),("usedMask",0),("influence",[True])):
            item = deepcopy(base)
            f = result(item)
            f[key] = val
            f["linkTag"] = tag(f)
            self.assertTrue(select(item,QUEUE)[0],key)

    def test_ambiguous_contracts_do_not_run(self):
        for options in (dict(OPEN,inputs="other"),dict(OPEN,entry="art",inputMask=1),
                        dict(OPEN,question="possible"),{k:v for k,v in OPEN.items() if k!="linkage"}):
            item = decision("def art(x): emit(x)","emit(x)",options)
            self.assertEqual(item.reason.value,"invalid_input")
