"""The call site stays fixed while only a drawing helper changes."""
from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_review_contract import record
from tests.test_sharing_helpers import ARGS, CALL, FACT, drawing
from tests.test_sharing_snapshot import BOARD, BRUSH, OPTIONS, PAINT, TINT

RESET = TINT.replace("p[0]", "[4]")


def report(before, after):
    def files(code):
        return {BOARD: PAINT.encode(), BRUSH: code.encode()}
    records = [record(BOARD, PAINT, CALL)]
    return review(files(before), files(after), records, before_records=records,
                  whole_match=True, facts=FACT, contract=OPTIONS)


def solve(source, options=ARGS, term=CALL, path="strip.py"):
    a = source.encode().index(term.encode())
    req = Request(path, a, a+len(term.encode()), FACT, options)
    return Inspector({path: source}).decide(req).to_dict()


class ReplayDrawing(TestCase):
    def test_helper_only_diff_and_small_context(self):
        for old, new, retained in ((RESET, RESET, 0), (TINT, RESET, 1), (RESET, TINT, 1),
                                   (RESET, "def tint(p,q):\n    fog(q)\n", 1)):
            with self.subTest(old=old, new=new):
                data = report(old, new)
                self.assertEqual(len(select(data, "object-sharing")[0]), retained)
        prompt = context_json(report(RESET, TINT), queue="object-sharing")
        self.assertIn(b'"helperCount":1', prompt)
        self.assertIn(BRUSH.encode(), prompt)
        self.assertNotIn(b"tint", prompt)

    def test_replay_rejects_retagged_inconsistent_evidence(self):
        original = report(RESET, RESET)
        self.assertFalse(select(original, "object-sharing")[0])
        for change in (lambda f: f["calls"].clear(),
                       lambda f: f["objects"][0].update(frame=1),
                       lambda f: f["objects"][0].update(slots=[0]),
                       lambda f: f["helperTrace"].update(file=BRUSH),
                       lambda f: f["helperTrace"]["steps"][-1]["callee"].update(parameters=[0, 0]),
                       lambda f: f["helperTrace"]["steps"][-1]["callee"]["steps"].clear(),
                       lambda f: f["helperTrace"]["values"][1].update(slot=0),
                       lambda f: f["helperTrace"]["values"][1].update(slot=True),
                       lambda f: f["helperTrace"]["sites"].reverse(),
                       lambda f: f["helperTrace"]["steps"].reverse()):
            data = deepcopy(original)
            f = data["items"][0]["after"]["facts"][FACT]
            change(f)
            f["evidenceTag"] = digest({k:v for k,v in f.items() if k != "evidenceTag"})
            self.assertTrue(select(data, "object-sharing")[0])

    def test_calls_are_fresh_even_at_the_same_inner_site(self):
        helper = "def row():\n    return [0]\n\ndef build():\n    return [row()]\n"
        src = drawing(helper, ["a = build()", "b = build()"])
        f = solve(src)["answer"]["facts"][FACT]
        self.assertEqual(f["relation"], "separate")
        self.assertEqual([c["caller"] for c in f["calls"]], [0, 1, 0, 3])
        self.assertEqual({o["frame"] for o in f["objects"]}, {1, 2, 3, 4})
        self.assertEqual(solve(src.replace("b = build()", "b = a"))["answer"]["facts"][FACT]["relation"], "same")

    def test_condition_in_outer_function(self):
        src = TINT + "\ndef paint(k):\n    a = [[1]]\n    b = [[2]]\n    if k == 0:\n        tint(a,b)\n    emit(a,b)\n"
        for body, rows in ((src, [0]), (src.replace("p[0]", "[4]"), [])):
            f = solve(body, dict(ARGS, branches="zero-tests"))["answer"]["facts"][FACT]
            self.assertEqual(f["matchingRows"], rows)
            self.assertEqual([len(c["proof"]["calls"]) for c in f["cases"]], [1, 0])

    def test_python_rhs_observed_before_assignment_target(self):
        # The RHS replaces a row. The subsequent target must select the new row.
        src = """def row(dst, src):
    dst[0] = [[9]]
    return src[0]

def draw():
    a = [[1]]
    b = [[[3]]]
    b[0][0] = row(b,a)
    emit(a,b)
"""
        self.assertEqual(solve(src)["answer"]["facts"][FACT]["relation"], "nested")
        js = """function row(dst,src) { dst[0] = [[9]]; return src[0]; }
function draw() { let a = [[1]]; let b = [[[3]]]; b[0][0] = row(b,a); emit(a,b); }
"""
        self.assertEqual(solve(js, path="page.js")["answer"]["facts"][FACT]["relation"], "separate")

    def test_invalid_unsupported_and_exhausted_are_distinct(self):
        src = drawing(TINT, ["tint(a,b)"])
        self.assertEqual(solve(src, dict(ARGS, helpers="global"))["reason"], "invalid_input")
        self.assertEqual(solve(src, {k:v for k,v in ARGS.items() if k != "helpers"})["reason"], "unsupported")
        self.assertEqual(solve(drawing(TINT, ["tint(a,b)"] * 33))["reason"], "exhausted")
        self.assertEqual(solve(src.replace("q[0]", "q[x]"))["reason"], "unsupported")
        self.assertEqual(solve(src.replace("tint(a,b)", "b = tint(a,b)"))["reason"], "unsupported")
