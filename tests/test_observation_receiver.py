from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_queue import select


FACT, QUEUE = "argument_dependency", "argument-dependency"
OPTS = dict(inputMask=1, outputMask=1, entry="sketch")
BODY = {
    "java":"class Lesson {static void sketch(int x,int y) { %s; }}",
    "py":"def sketch(x,y):\n    %s\n",
    "js":"function sketch(x,y) { %s; }",
    "ts":"function sketch(x:number,y:number):void { %s; }",
    "tsx":"function sketch(x:number,y:number):void { %s; }",
    "ets":"function sketch(x:number,y:number):void { %s; }",
    "go":"package art\nfunc sketch(x int, y int){ %s }\n",
    "rs":"fn sketch(x:i32,y:i32) { %s; }",
    "c":"void sketch(int x, int y) { %s; }",
    "cpp":"void sketch(int x, int y) { %s; }",
}


def probe(ext, call, queue=False):
    src = BODY[ext] % call
    path = "Lesson." + ext
    start = src.index(call)
    end = start+len(call)
    if queue:
        item = dict(file=path, ruleId="mark", text=call, range=dict(byteOffset=dict(start=start,end=end)))
        return review(None, {path:src.encode()}, [item], whole_match=True, facts=FACT, contract=OPTS)
    req = Request(path, start, end, FACT, OPTS)
    result = Inspector({path:src}).decide(req)
    return result.answer["facts"][FACT]


class DottedReceiver(TestCase):
    def test_dotted_names_only_at_an_observation(self):
        for ext in BODY:
            with self.subTest(language=ext):
                f = probe(ext, "page.brush.draw(y)")
                if ext in ("c","cpp","rs"):
                    # A field access may carry unverified native storage
                    # or a reference conversion at the call boundary.
                    self.assertEqual(f["comparison"], "unknown", f)
                    self.assertTrue(select(probe(ext,"page.brush.draw(y)",True),QUEUE)[0])
                    continue
                self.assertEqual(f["comparison"],"absent",f)
                self.assertEqual(f["dependencies"],[2])
                self.assertEqual(probe(ext,"page.draw(x)")["comparison"],"present")
                self.assertNotIn("brush", str(f))

    def test_dynamic_paths_and_optional_calls_remain_unknown(self):
        for ext, call in (("java","build().draw(y)"),("py","make().draw(y)"),
                          ("js","page[x].draw(y)"),("ts","page?.brush.draw(y)"),
                          ("js","page[method](y)"),("js","page.brush.draw?.(y)"),
                          ("cpp","p->draw(y)"),("go","page[x].draw(y)")):
            with self.subTest(ext=ext,call=call):
                self.assertEqual(probe(ext,call)["comparison"],"unknown")
        self.assertEqual(probe("py","a.b.c.d.e.f.g.draw(y)")["status"],"exhausted")

    def test_recheck_receiver_before_deferral(self):
        p = probe("java","page.brush.draw(y)",True)
        self.assertFalse(select(p,QUEUE)[0])
        f = p["items"][0]["after"]["facts"][FACT]
        f["observationReceiver"]["byteOffset"]["start"] += 1
        self.assertTrue(select(p,QUEUE)[0])
