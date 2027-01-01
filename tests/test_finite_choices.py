"""Finite classroom pen settings, grouped by the unselected input."""
from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_review_contract import record

FILE, FACT, QUEUE = "card.py", "argument_policy", "argument-policy"
SITE = "draw(x,y)"
OPTIONS = dict(model="finite-choices", domains=[[0, 1, 2], [0, 1]], inputMask=1,
               outputMask=1, allowedTuples=[[0], [1]])
BASE = "def card(u,p):\n    x = u\n    y = p\n    draw(x,y)\n"


def inspect(src, **options):
    page = review(None, {FILE: src.encode()}, [record(FILE, src, SITE)], whole_match=True,
                  facts=FACT, contract=dict(OPTIONS, **options))
    return page, page["items"][0]["after"]["facts"][FACT]


class FiniteChoices(TestCase):
    def check(self, src, expected, **options):
        page, f = inspect(src, **options)
        self.assertEqual(f["comparison"], expected, f.get("reasons"))
        self.assertEqual(bool(select(page, QUEUE)[0]), expected != "absent")
        return page, f

    def test_only_two_reached_rows(self):
        src = BASE.replace(SITE, "if p != 0:\n        return\n    y = u - 1\n"
                           "    if y == 0:\n        return\n    " + SITE)
        _, f = self.check(src, "present")
        self.assertEqual(f["classes"], [0, None, None, None, 1, None])
        self.assertEqual(f["admitted"], [0])
        self.assertEqual(f["changeWitness"], [0, 4])
        self.assertEqual(f["policyWitness"], [0, 4])
        self.assertIsNotNone(f["reachWitness"])

    def test_allowed_changes_and_fixed_p(self):
        _, f = self.check(BASE, "absent", allowedTuples=[[2], [0], [1]])
        self.assertEqual(f["admitted"], [0, 1, 2])
        self.assertIsNotNone(f["changeWitness"])
        self.assertIsNone(f["policyWitness"])
        _, f = self.check(BASE.replace("x = u", "x = p + 2").replace("y = p", "y = u"), "absent")
        self.assertEqual(f["classes"], [0, 1, 0, 1, 0, 1])
        self.assertIsNone(f["changeWitness"])

    def test_reach_only(self):
        src = BASE.replace(SITE, "if x != 0:\n        return\n    " + SITE)
        _, f = self.check(src, "absent", allowedTuples=[])
        self.assertEqual(f["classes"], [0, 0, None, None, None, None])
        self.assertIsNotNone(f["reachWitness"])
        self.assertIsNone(f["policyWitness"])

    def test_pairs_are_not_independent_coordinate_sets(self):
        _, f = self.check(BASE, "present", outputMask=3, allowedTuples=[[0, 0], [1, 1], [2, 0]])
        self.assertEqual(f["classes"], list(range(6)))
        self.assertEqual(f["admitted"], [0, 3, 4])

    def test_unknowns_stay_selected(self):
        for prefix, value in (("", "fog(u)"), ("def mix(a,b):\n    return mix(a,b)\n", "mix(u,p)"),
                              ("", "32767 + u")):
            self.check(prefix + BASE.replace("x = u", "x = " + value), "unknown")
        self.check(BASE.replace(SITE, "if x == 0:\n        return\n    if x != 0:\n        return\n    " + SITE),
                   "unknown")

    def test_proof_integrity_and_isolation(self):
        page, f = self.check(BASE, "absent", allowedTuples=[[0], [1], [2]])
        self.assertEqual(f["evidenceTag"], digest({k:v for k,v in f.items() if k != "evidenceTag"}))
        stale, proof = deepcopy((page, f))
        proof["evidenceTag"] = "0" * 64
        self.assertTrue(select(stale, QUEUE)[0])
        for edit in (dict(classes=[0]*5), dict(admitted=[3]), dict(policyWitness=[0, 1])):
            altered, proof = deepcopy((page, f))
            proof.update(edit)
            proof["evidenceTag"] = digest({k:v for k,v in proof.items() if k != "evidenceTag"})
            self.assertTrue(select(altered, QUEUE)[0])
        self.assertFalse(select(page, QUEUE)[0])

    def test_helper_privacy(self):
        src = "def pigmentMix(a,b):\n    return a+b\n" + BASE.replace("x = u", "x = pigmentMix(u,6193)")
        page, _ = self.check(src, "present")
        for text in (b"pigmentMix", b"6193", b"6194"):
            self.assertNotIn(text, context_json(page, queue=QUEUE))

    def test_default_and_bad_contracts(self):
        start = BASE.index(SITE)
        default = {k:v for k,v in OPTIONS.items() if k != "allowedTuples"}
        req = Request(FILE, start, start + len(SITE), FACT, default)
        self.assertEqual(Inspector({FILE: BASE}).decide(req).answer["facts"][FACT]["admitted"], [])
        for edit in (dict(inputMask=0), dict(outputMask=0), dict(allowedTuples=[[1, 2]])):
            request = Request(FILE, start, start + len(SITE), FACT, dict(OPTIONS, **edit))
            self.assertEqual(Inspector({FILE: BASE}).decide(request).reason.value, "invalid_input")

    def test_shared_subtrees_do_not_hide_call_depth(self):
        helpers = ["def pigment0(x): return x"]
        for i in range(1,7):
            helpers.append(f"def pigment{i}(x): return pigment{i-1}(x)")
        body = BASE.replace("x = u","x = pigment0(u) + pigment6(u)")
        page,f = self.check("\n".join(helpers)+"\n"+body,"unknown")
        self.assertEqual(f["status"],"exhausted")
        self.assertNotIn("classes",f)
        self.check("\n".join(helpers)+"\n"+body.replace("pigment6","pigment5"),"present")

    def test_distinct_integer_domains_and_negative_intermediate(self):
        src = BASE.replace("x = u","x = -(u - p)")
        _,f = self.check(src,"present",domains=[[-5,0,3],[1]],allowedTuples=[[6],[-2]])
        self.assertEqual(f["classes"],[0,1,2])
        self.assertEqual(f["admitted"],[0,2])
        for domains in ([[0,0],[1]], [[False,1],[0]], [[1],[]], [list(range(8))]*3):
            q = Request(FILE,BASE.index(SITE),BASE.index(SITE)+len(SITE),FACT,dict(OPTIONS,domains=domains))
            self.assertEqual(Inspector({FILE:BASE}).decide(q).reason.value,"invalid_input")

    def test_group_summary_agrees_with_all_row_pairs(self):
        from itertools import combinations, product
        from jstring.finite_choices import _pairs
        for table in product((None,0,1,2),repeat=4):
            for mask in (1,2,3):
                groups = ((0,2),(1,3)) if mask==1 else ((0,1),(2,3)) if mask==2 else (range(4),)
                pairs = [(a,b) for group in groups for a,b in combinations(group,2) if table[a]!=table[b]]
                answer = _pairs([2,2],mask,table,{0,1})
                for field,fn in (("changeWitness",lambda a,b:None not in (a,b)),
                                 ("reachWitness",lambda a,b:None in (a,b)),
                                 ("policyWitness",lambda a,b:None not in (a,b) and 2 in (a,b))):
                    valid = [[a,b] for a,b in pairs if fn(table[a],table[b])]
                    self.assertIn(answer[field],valid or [None])
