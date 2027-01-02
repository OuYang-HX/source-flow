"""Observable holders, distinct symbolic values and budget exhaustion."""
import json
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from tests.test_expression_reuse_queue import FACT,QUEUE,OPTIONS,PATH,TERM,paint
from tests.test_review_contract import record


def page(prefix,term=TERM,*,root=None):
    src = paint(prefix,root or term)
    return review(None,{PATH:src.encode()},[record(PATH,src,term)],whole_match=True,facts=FACT,contract=OPTIONS)


def result(r):
    return r["items"][0]["after"]["facts"][FACT]


class Reuse(TestCase):
    def test_holder_identity_is_separate_from_availability(self):
        separate = result(page("    if x > 3:\n        a = x+y\n    else:\n        b = y+x\n"))
        common = result(page("    if x > 3:\n        a = x+y\n    else:\n        a = y+x\n"))
        self.assertEqual((separate["coverage"],separate["paths"],separate["commonSlots"]),("all",2,[]))
        self.assertEqual((common["coverage"],len(common["commonSlots"])),("all",1))
        self.assertEqual([r["line"] for r in common["holders"]],[3,5])

    def test_only_paths_to_the_site_count(self):
        f = result(page("    if x > 0:\n        return 2\n    size = y + x\n",root="size + (x + y)"))
        self.assertEqual((f["paths"],f["availablePaths"]),(1,1))

    def test_operand_identity_does_not_assume_reassociation(self):
        first = "    size = (x + 137) + y\n"
        positive = page(first,"y + (137 + x)")
        self.assertEqual(result(positive)["comparison"],"present")
        for expr in ("(x + y) + 137","y + (x + 138)","y - (x + 137)"):
            self.assertEqual(result(page(first,expr))["coverage"],"none")
        clean = json.loads(context_json(positive,queue=QUEUE))["items"][0]["after"]["facts"][FACT]
        self.assertEqual(clean["holderLines"],[2])
        self.assertNotIn("137",str(clean))
        self.assertNotIn("137",json.dumps(result(positive)).split("evidenceTag")[0])

    def test_unknown_calls_and_path_exhaustion(self):
        for body in ("    size = f(x)\n","    check(x)\n","    while x > 0:\n        x = 3\n"):
            report = page(body)
            self.assertEqual(result(report)["comparison"],"unknown")
            self.assertTrue(select(report,QUEUE)[0])
        prefix = "    a = 1\n"+"    if x > 0:\n        a = 2\n"*7
        capped = result(page(prefix))
        self.assertEqual(capped["status"],"exhausted",capped["reasons"])

    def test_dynamic_type_contradiction(self):
        src = "def shade(x: str, y: str):\n    cached = x + y\n    return x + y\n"
        start = src.rindex(TERM)
        f = Inspector({PATH:src}).decide(Request(PATH,start,start+len(TERM),FACT,OPTIONS)).answer["facts"][FACT]
        self.assertEqual(f["comparison"],"unknown")
