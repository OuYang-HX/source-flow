"""A PR edits only the supplied helper. All observation lines are unchanged."""
from unittest import TestCase

from jstring.review import review
from jstring.review_queue import select
from tests.test_integer_context import change
from tests.test_review_contract import record


OPTIONS = dict(helpers="snapshot",selection="argument",argument=0,minParameter=0,
               maxParameter=4,minAllowed=0,maxAllowed=5)


def drawings():
    yield "Draw.java", "Hue.java", "class Draw { static void draw(int x) { emit(Hue.gain(x)); } }", (
        "class Hue { static int gain(int n) { return n+1; } }"), "emit(Hue.gain(x))"
    yield "draw.go","hue.go", "package art\nfunc draw(x int){ emit(gain(x)) }\n", (
        "package art\nfunc gain(n int) int { return n+1 }\n"), "emit(gain(x))"
    yield "draw.py","hue.py","from hue import gain\ndef draw(x):\n    emit(gain(x))\n", (
        "def gain(n):\n    return n+1\n"), "emit(gain(x))"
    yield "lib.rs","hue.rs","mod hue; fn draw(x: i32) { emit(hue::gain(x)); }", (
        "pub fn gain(n:i32) -> i32 { n+1 }"), "emit(hue::gain(x))"
    for ext in ("c","cpp"):
        yield "draw."+ext,"hue."+ext,"int gain(int n); void draw(int x) { emit(gain(x)); }", (
            "int gain(int n) { return n+1; }"), "emit(gain(x))"
    for ext in ("js","ts","tsx","ets"):
        typ,proc = ("","") if ext=="js" else (":number",":void")
        yield ("draw."+ext,"hue."+ext,
               'import { gain } from "./hue"; function draw(x'+typ+')'+proc+' { emit(gain(x)); }',
               "export function gain(n"+typ+")"+typ+" { return n+1; }","emit(gain(x))")


class SnapshotReview(TestCase):
    def test_only_a_helper_changes(self):
        for path,target,src,body,term in drawings():
            with self.subTest(path=path):
                old = {path:src.encode(),target:body.encode()}
                def edit(expr):
                    head = {path:old[path]}
                    if expr:
                        head[target] = body.replace("n+1",expr).encode()
                    return review(old,head,[record(path,src,term)],before_records=[record(path,src,term)],
                                  facts="guarded_range",contract=OPTIONS,whole_match=True)

                before = edit("1+n")
                self.assertFalse(select(before,"guarded-range")[0])
                self.assertFalse(select(before,"range-change")[0])
                page = edit("n+2")
                self.assertTrue(select(page,"guarded-range")[0])
                self.assertEqual(change(page)["first"],dict(input=0,change="value",before=1,after=2))
                missing = edit(None)
                self.assertTrue(select(missing,"range-change")[0])
                f = missing["items"][0]["after"]["facts"]["guarded_range"]
                self.assertEqual(f["comparison"],"unknown")
