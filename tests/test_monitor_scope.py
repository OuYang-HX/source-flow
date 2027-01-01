from copy import deepcopy
import json
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select

FACT, FILE, QUEUE = "monitor_scope", "Hue.java", "monitor-scope"
HOLD = "private static final Object pen = new Object();"
OTHER = HOLD.replace("pen", "cap")
WRITE = "void ink(){synchronized(Hue.pen){Hue.n = 5;}}"
SAMPLE = "class Hue {" + HOLD + OTHER + "static int n;" + WRITE + "void tint(){synchronized(pen){n=1;}} }"
FILL = "n = new Hue()"
NESTED = "class Hue {static Hue n; static void draw(){synchronized(Hue.class){if(null==n){if(n==null){n = new Hue();}}}}}"


def hit(src, needle):
    start = src.encode().index(needle.encode())
    return dict(file=FILE, ruleId="ink", text=needle, range=dict(
        byteOffset=dict(start=start, end=start+len(needle.encode()))))


def solve(src, model="common", needle="Hue.n = 5"):
    span = hit(src, needle)["range"]["byteOffset"]
    request = Request(FILE, span["start"], span["end"], FACT, dict(model=model))
    return Inspector({FILE: src}).decide(request).to_dict()


def report(src, model="common", needle="Hue.n = 5"):
    return review(None, {FILE: src.encode()}, [hit(src, needle)], whole_match=True, facts=FACT,
                  contract={"model": model})


class MonitorScope(TestCase):
    def test_identity_and_privacy(self):
        row = solve(SAMPLE)["answer"]["facts"][FACT]
        self.assertEqual(row["comparison"], "absent")
        self.assertEqual(row["locks"][0]["declaration"], row["peer"]["locks"][0]["declaration"])
        self.assertNotIn("pen", json.dumps(row))
        distinct = SAMPLE.replace("synchronized(pen)", "synchronized(cap)")
        self.assertTrue(select(report(distinct), QUEUE)[0])
        self.assertIn(b'"peerLine":1', context_json(report(distinct), queue=QUEUE))

    def test_binding_and_budget(self):
        for item in (SAMPLE.replace("void ink()", "void ink(int pen)"),
                     SAMPLE.replace("static int", "int"), SAMPLE.replace("Hue {", "Hue extends Color {"),
                     SAMPLE.replace("n=1;", "n=1;n=1;"), SAMPLE.replace("Hue.pen", "new Object()"),
                     SAMPLE.replace("void tint()", "void tint(int Hue)")):
            self.assertEqual(solve(item)["reason"], "unsupported")
        deep = SAMPLE.replace("Hue.n = 5;", "{"*18 + "Hue.n = 5;" + "}"*18)
        self.assertEqual(solve(deep)["reason"], "exhausted")

    def test_check_depth_and_effects(self):
        for src, status in ((NESTED, "absent"), (NESTED.replace("synchronized(Hue.class){if(null==n)",
                                            "if(null==n){synchronized(Hue.class)"), "present")):
            row = solve(src, "double", FILL)["answer"]["facts"][FACT]
            self.assertEqual(row["comparison"], status)
        self.assertEqual(solve(NESTED.replace("synchronized(Hue.class)", ""), "double", FILL)["reason"],
                         "unsupported")

    def test_replay_before_deferral(self):
        for clean, changes in (
            (report(SAMPLE), [lambda f: f.update(peer=None), lambda f: f.update(volatile=True),
                              lambda f: f["peer"].update(locks=[]), lambda f: f["peer"].update(method=f["method"]),
                              lambda f: f["locks"][0].update(kind="instance"),
                              lambda f: f["locks"][0].update(site=f["site"]),
                              lambda f: f["peer"]["locks"][0].update(declaration=f["field"])]),
            (report(NESTED, "double", FILL), [lambda f: f["checks"][0].update(depth=0),
                                              lambda f: f["checks"][1].update(depth=True),
                                              lambda f: f["checks"].reverse(), lambda f: f.update(locks=[])])):
            self.assertFalse(select(clean, QUEUE)[0])
            for change in changes:
                message = deepcopy(clean)
                change(message["items"][0]["after"]["facts"][FACT])
                self.assertTrue(select(message, QUEUE)[0])
