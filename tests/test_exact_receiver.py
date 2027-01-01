"""An explicit Java receiver binds the route to one drawing instance."""

from copy import deepcopy
from unittest import TestCase

from jstring.review import review
from jstring.review_queue import select
from tests.test_argument_language import report
from tests.test_review_contract import record


PATH = "Page.java"
TEXT = dict(model="text", selection="sequence", question="changes",
            entry="paint", inputMask=1, receiver="exact")
WORDS = """// 画板
class Page {
    void caption(String ink) {}
    void line(String shade) { caption(shade); }
    void paint(String x, String y) { this.line(y); }
}
"""
ROUTE = """// 画笔
class Page {
    void dot(int ink) {}
    void line(int shade) { this.dot(shade); }
    void paint(int x) { line(x); }
    void border(int y) { dot(y); }
}
"""


def context(src, model="entry", **options):
    contract = dict(model=model, entry="paint", receiver="exact", **options)
    return review(None, {PATH: src.encode()}, [record(PATH, src, "this.dot(shade)")],
                  whole_match=True, facts="call_contexts", contract=contract)


def fact(page, name):
    return page["items"][0]["after"]["facts"][name]


class ExactReceiver(TestCase):
    def check(self, page, name, src, expected):
        f = fact(page, name)
        self.assertEqual(f["comparison"], expected, f.get("reasons"))
        self.assertEqual(bool(select(page, name.replace("_", "-"))[0]), expected != "absent")
        if expected != "unknown":
            self.assertEqual(f["receiver"], "exact")
            self.assertEqual(f["receiverSite"], dict(file=PATH, line=2, byteOffset=dict(
                start=src.encode().index(b"class Page"), end=src.encode().rindex(b"}") + 1)))

    def test_text_influence_through_this_and_implicit_calls(self):
        for argument, expected in (("y", "absent"), ("x", "present")):
            src = WORDS.replace("this.line(y)", f"this.line({argument})")
            self.check(report(src, "caption(shade)", TEXT, path=PATH),
                       "argument_language", src, expected)

    def test_default_does_not_assume_one_instance(self):
        options = dict(TEXT)
        del options["receiver"]
        self.check(report(WORDS, "caption(shade)", options, path=PATH),
                   "argument_language", WORDS, "unknown")

    def test_transfer_checks_the_selected_instance_path(self):
        opts = dict(entry="paint", receiver="exact", inputMask=1, outputMask=2,
                    where=[dict(argument=0, op="eq", value="paper")])
        for arg, expected in (("x", "present"), ("y", "absent")):
            src = WORDS.replace("caption(String ink)", "caption(String kind, String ink)")
            src = src.replace("caption(shade)", 'this.caption("paper", shade)')
            src = src.replace("this.line(y)", f"line({arg})")
            row = record(PATH, src, 'this.caption("paper", shade)')
            page = review(None, {PATH: src.encode()}, [row], whole_match=True,
                          facts="argument_transfer", contract=opts)
            self.check(page, "argument_transfer", src, expected)

    def test_entry_and_shared_target(self):
        self.check(context(ROUTE), "call_contexts", ROUTE, "present")
        for src, expected in ((ROUTE, "present"), (ROUTE.replace("dot(y);", ""), "absent")):
            self.check(context(src, "shared-target", other="border"),
                       "call_contexts", src, expected)

    def test_reentry_requires_an_active_target(self):
        self.check(context(ROUTE, "reentry"), "call_contexts", ROUTE, "absent")
        cycle = ROUTE.replace("dot(int ink) {}", "dot(int ink) { this.line(ink); }")
        self.check(context(cycle, "reentry"), "call_contexts", cycle, "present")

    def test_inheritance_overload_static_entry_and_another_instance(self):
        for old, new in (("class Page", "class Page extends Canvas"),
                         ("void line", "void line() {} void line"),
                         ("void paint(int x) { line(x); }", "static void paint(int x) {}"),
                         ("line(x);", "new Page().line(x);")):
            with self.subTest(change=new):
                src = ROUTE.replace(old, new)
                self.check(context(src), "call_contexts", src, "unknown")

    def test_nested_class_and_deferred_lambda(self):
        nested = "class Frame {\n" + ROUTE + "}\n"
        deferred = ROUTE.replace("this.dot(shade);", "Runnable later = () -> this.dot(shade);")
        for src in (nested, deferred):
            with self.subTest(src=src):
                self.check(context(src), "call_contexts", src, "unknown")

    def test_queue_requires_intact_receiver_evidence(self):
        for page, name in ((report(WORDS, "caption(shade)", TEXT, path=PATH), "argument_language"),
                           (context(ROUTE, "reentry"), "call_contexts")):
            queue = name.replace("_", "-")
            self.assertFalse(select(page, queue)[0])
            for edit in (lambda f: f.pop("receiverSite"),
                         lambda f: f.update(receiver="other"),
                         lambda f: f["receiverSite"].update(file="Frame.java"),
                         lambda f: f["receiverSite"]["byteOffset"].update(end=1)):
                changed = deepcopy(page)
                edit(fact(changed, name))
                self.assertTrue(select(changed, queue)[0])

    def test_invalid_mixed_and_outside_receiver_questions(self):
        with self.assertRaises(ValueError):
            report(WORDS, "caption(shade)", dict(TEXT,receiver="any"), path=PATH)
        py = "def paint(x): draw(x)\n"
        result = report(py,"draw(x)",TEXT)
        self.assertEqual(fact(result,"argument_language")["comparison"],"unknown")
        foreign = WORDS.replace("caption(shade)", "new Page().caption(shade)")
        self.check(report(foreign,"new Page().caption(shade)",TEXT,path=PATH),
                   "argument_language",foreign,"unknown")

    def test_same_snapshot_keeps_hypotheses_separate(self):
        from jstring import Inspector, Request
        view = Inspector({PATH: WORDS})
        start = WORDS.encode().index(b"caption(shade)")
        for exact in (False,True,False,True):
            options = dict(TEXT)
            if not exact:
                del options["receiver"]
            request = Request(PATH,start,start+len("caption(shade)"),"argument_language",options)
            reply = view.decide(request).to_dict()
            self.assertEqual(reply["reason"],"solved" if exact else "unsupported")
