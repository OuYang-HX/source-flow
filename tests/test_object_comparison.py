"""Identity, graph sharing and ordered equality answer different questions."""
from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_review_contract import record

FACT, QUEUE = "object_comparison", "object-comparison"
PATH = "draw.py"
OPTIONS = dict(expect="contents", helpers="locals")
TERM = "a is b"


def scene(rows, term=TERM):
    return "def draw():\n    " + "\n    ".join([*rows, "return "+term]) + "\n"


def ask(rows, term=TERM, options=OPTIONS):
    src = scene(rows, term)
    offset = src.index(term)
    req = Request(PATH, offset, offset+len(term), FACT, options)
    return Inspector({PATH:src}).decide(req).to_dict()


def compare(before, after):
    old, new = scene(before), scene(after)
    return review({PATH:old.encode()}, {PATH:new.encode()}, [record(PATH,new,TERM)],
                  before_records=[record(PATH,old,TERM)], whole_match=True, facts=FACT, contract=OPTIONS)


class ObjectComparison(TestCase):
    def test_shared_and_independent_children_can_have_equal_contents(self):
        for row, relation in (("b = a", "same"), ("b = a.copy()", "nested"),
                              ("b = [[3], [3]]", "separate")):
            steps = ["v = [3]", "a = [v, v]", row]
            for op in ("is", "is not"):
                f = ask(steps, "a "+op+" b")["answer"]["facts"][FACT]
                self.assertEqual(f["relation"], relation)
                self.assertTrue(f["contentsEqual"])
                self.assertEqual(f["expected"], op == "is")
                self.assertEqual(f["actual"], (op == "is") == (relation == "same"))
                self.assertIsNone(f["firstDifference"])

    def test_content_comparison_when_identity_is_expected(self):
        options = dict(OPTIONS, expect="identity")
        f = ask(["a = [1]", "b = [1]"], "a == b", options)["answer"]["facts"][FACT]
        self.assertTrue(f["actual"])
        self.assertFalse(f["expected"])
        self.assertEqual(f["comparison"], "present")

    def test_first_mismatch_path(self):
        for b, path, reason in (("[[1],[0,4]]", [1,1], "element"), ("[[1],[0]]", [1,1], "length"),
                                ("[[1],0]", [1], "shape"), ("[]", [0], "length")):
            f = ask(["a = [[1],[0,2+1]]", "b = "+b])["answer"]["facts"][FACT]
            self.assertEqual(f["firstDifference"], dict(path=path, reason=reason))
            self.assertEqual(f["comparison"], "absent")

    def test_cyclic_and_unknown_inputs(self):
        for rows in (["a = [1]", "a[0] = a", "b = a"],
                     ["a = [4]", "b = shade()"], ["a = [1]", "b = [1.0]"]):
            self.assertEqual(ask(rows)["reason"], "unsupported")
        for params in (dict(expect="contents"), dict(OPTIONS, helpers=True), dict(OPTIONS, expect="auto")):
            self.assertEqual(ask([], options=params)["reason"], "invalid_input")

    def test_guard_and_explicit_sibling_helper(self):
        expr = "a !== b"
        src = """import { copy } from "./strip";
function draw() {
    let a = [[1]];
    let b = copy(a);
    if (a !== b) { return 1; }
    return 0;
}"""
        data = review(None, {"page.js":src.encode(), "strip.js":b"export function copy(x){ return x.slice(); }"},
                      [record("page.js",src,expr)], facts=FACT, contract=dict(OPTIONS,helpers="snapshot"),
                      whole_match=True)
        f = data["items"][0]["after"]["facts"][FACT]
        self.assertTrue(f["contentsEqual"])
        self.assertNotEqual(f["expected"], f["actual"])
        self.assertIn(b'"identityEqual":false', context_json(data, queue=QUEUE))

    def test_queue_both_sides_and_retagged_evidence(self):
        different = ["a = [3]", "b = [7]"]
        equal = ["a = [3]", "b = [3]"]
        for old, new, size in ((different, different, 0), (equal, different, 1), (different, equal, 1)):
            self.assertEqual(len(select(compare(old,new), QUEUE)[0]), size)
        base = compare(different, different)
        for change in (lambda f: f.update(identityEqual=True), lambda f: f.update(firstDifference=None),
                       lambda f: f["helperTrace"]["steps"][1]["value"]["items"][0].update(ordinal=3),
                       lambda f: f.update(operatorSite=f["site"]), lambda f: f.update(roots=[1,0])):
            data = deepcopy(base)
            f = data["items"][0]["after"]["facts"][FACT]
            change(f)
            f["evidenceTag"] = digest({k:v for k,v in f.items() if k != "evidenceTag"})
            self.assertTrue(select(data, QUEUE)[0])
