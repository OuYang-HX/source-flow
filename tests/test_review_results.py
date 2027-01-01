"""Only declaration-backed, wholly void method inventories can be put aside."""
from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select

FILE = "Lesson.java"
METHOD = "void draw(Brush brush) { brush.mark(4); clear(); }"
PREFIX = "// 色彩\nclass Lesson { void clear() {} "
BRUSH = "class Brush { void mark(int n) {} void mark(String s) {} }"
OTHER = "class Brush { int mark(int n) { return 4; } void mark(String s) {} }"
SPEC = dict(group="snapshot-results")
FACT, QUESTION = "routine_profile", "discarded-result"


def source(brush=BRUSH, method=METHOD):
    return {FILE: (PREFIX+method+" }").encode(), "Brush.java":brush.encode()}


def match(method=METHOD):
    start = len(PREFIX.encode())
    return dict(file=FILE, ruleId="method", text=method,
                range=dict(byteOffset=dict(start=start, end=start+len(method.encode()))))


def _review(brush=BRUSH, method=METHOD, before=None):
    return review(before, source(brush, method), [match(method)], whole_match=True, facts=FACT, contract=SPEC)


class ResultQueue(TestCase):
    def test_whole_method(self):
        report = _review()
        facts = report["items"][0]["after"]["facts"][FACT]
        self.assertEqual(facts["counts"], {"voidCall":2})
        self.assertEqual([s["file"] for s in facts["events"][0]["support"]], ["Brush.java"]*2)
        selected, counts = select(report,QUESTION)
        self.assertFalse(selected)
        self.assertEqual(counts["deferred"], 1)
        self.assertTrue(report["items"][0]["needsReview"])
        for item in (_review(OTHER), _review(""), _review(method="void draw() {}"),
                     _review("class Brush { int mark(int n) {return 1;} }")):
            self.assertTrue(select(item,QUESTION)[0])
            self.assertNotIn(b"brush.mark",context_json(item,queue=QUESTION))

    def test_both_sides_must_agree(self):
        self.assertTrue(select(_review(before=source(OTHER)),QUESTION)[0])
        self.assertTrue(select(_review(OTHER,before=source()),QUESTION)[0])

    def test_updated_uses_new_index_and_old_snapshot_survives(self):
        before = Inspector(source())
        point = match()["range"]["byteOffset"]
        def query(view, group):
            return view.decide(Request(FILE, point["start"], point["end"], FACT,
                                       dict(group=group))).to_dict()["answer"]["facts"][FACT]
        self.assertEqual(query(before,"calls")["counts"]["discardedCall"], 2)
        self.assertNotIn("_result_owners", vars(before))
        self.assertEqual(query(before,SPEC["group"])["counts"], {"voidCall":2})
        owners = before._result_owners
        current = before.updated(source(OTHER))
        self.assertEqual(query(current,SPEC["group"])["events"][0]["reason"], "mixed-results")
        self.assertIsNot(owners,current._result_owners)
        self.assertEqual(query(before,SPEC["group"])["counts"], {"voidCall":2})
        self.assertIs(before._result_owners,owners)

    def test_retain_malformed_proofs(self):
        report = _review()
        for damage in (lambda f:f["events"].pop(),
                       lambda f:f["events"][0].update(support=[]),
                       lambda f:f["events"][0]["support"][0].update(shape="value"),
                       lambda f:f["events"][0]["support"][0]["byteOffset"].update(end=True),
                       lambda f:f["events"][0]["site"].update(line=False),
                       lambda f:f.update(group="calls"),
                       lambda f:f["counts"].update(voidCall=True)):
            copy = deepcopy(report)
            damage(copy["items"][0]["after"]["facts"][FACT])
            self.assertTrue(select(copy,QUESTION)[0])
