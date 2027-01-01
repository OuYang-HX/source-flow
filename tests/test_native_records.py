"""Plain-struct copy, layout and declaration guards. No native compilation."""
from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_queue import select
from tests.test_argument_dependency import FACT, QUEUE


BASE = {
    "c": "struct Mix{int a;int b;};void show(int v){}",
    "cpp": "struct Mix{int a;int b;};void show(int v){}",
    "rs": "#[derive(Clone, Copy)] struct Mix{a:i32,b:i32} fn show(v:i32){}",
}
BODY = {
    "c": "void sketch(int x,int y){struct Mix p={x,y};",
    "cpp": "void sketch(int x,int y){Mix p{x,y};",
    "rs": "fn sketch(x:i32,y:i32){let mut p=Mix{b:y,a:x};",
}
COPY = {"c":"struct Mix q=p;", "cpp":"Mix q=p;", "rs":"let mut q=p;"}
PASS = {"c":"void line(struct Mix r){", "cpp":"void line(Mix r){", "rs":"fn line(r:Mix){"}


def edge(ext, arg, update="", *, body=None, base=None, callee=None, fields=True):
    call = "show(" + arg + ")"
    src = (base or BASE[ext]) + (callee + call + ";}" if callee else "")
    src += (body or BODY[ext]) + update + ("line(p)" if callee else call) + ";}"
    path = "sheet."+ext
    loc = src.encode().index(call.encode(), len((base or BASE[ext]).encode()))
    opts = dict(entry="sketch", inputMask=1, outputMask=1)
    if fields:
        opts.update(storage="fields")
    q = Request(path, loc, loc+len(call), FACT, opts)
    reply = Inspector({path:src}).decide(q).to_dict()
    if not reply["answer"]:
        raise AssertionError(reply)
    return reply["answer"]["facts"][FACT]


class NativeFields(TestCase):
    def test_local_copy_keeps_each_snapshot(self):
        for ext, copy in COPY.items():
            with self.subTest(ext=ext):
                f = edge(ext, "p.a", copy+"q.a=y;")
                self.assertEqual(f["dependencies"], [1], f)
                self.assertEqual(edge(ext, "q.a", copy+"q.a=y;")["dependencies"], [2])
                self.assertEqual(edge(ext, "q.a + p.a", copy+"p.a=y;")["dependencies"], [3])
                self.assertEqual(edge(ext, "p.b", "p.b=p.a;")["dependencies"], [1])
                self.assertFalse(edge(ext, "p.a", fields=False)["complete"])

    def test_transfer_to_field_parameter(self):
        for ext, callee in PASS.items():
            with self.subTest(ext=ext):
                f = edge(ext, "r.b", "p.b=x;", callee=callee)
                self.assertEqual(f["dependencies"], [1], f)
                self.assertGreater(f["invocations"], 0)
                self.assertEqual(edge(ext, "r.a+r.b", callee=callee)["dependencies"], [3])
                self.assertFalse(edge(ext, "r.a", callee=callee+"r.a=r.b;")["complete"])

    def test_native_negative_requires_layout_and_copies(self):
        for ext in BASE:
            with self.subTest(lang=ext):
                path = "tip."+ext
                src = BASE[ext] + BODY[ext] + COPY[ext] + "p.b=x;"
                pos, call = len(src.encode()), "show(q.b)"
                point = dict(file=path, ruleId="hue", text=call,
                             range=dict(byteOffset=dict(start=pos, end=pos+len(call))))
                policy = dict(entry="sketch", inputMask=1, outputMask=1, storage="fields")
                page = review(None, {path: (src+call+";}").encode()}, [point],
                              facts=FACT, whole_match=True, contract=policy)
                self.assertFalse(select(page, QUEUE)[0])
                for key, value in (("layout", None), ("declaredMember", {}), ("copies", []),
                                   ("copies", [None])):
                    copy = deepcopy(page)
                    f = copy["items"][0]["after"]["facts"][FACT]
                    row = next(r for r in f["nodes"] if r["kind"] == "field")
                    self.assertEqual(len(row["copies"]), 1)
                    row[key] = value
                    self.assertTrue(select(copy, QUEUE)[0])

    def test_derive_guard_and_rust_explicit_layout(self):
        for annotation in ("#[cfg(lesson)]", "#[derive(Clone, Copy, Debug)]"):
            src = annotation + BASE["rs"].split("] ")[1]
            self.assertFalse(edge("rs", "p.a", base=src)["complete"])
        bad = BODY["rs"].replace("b:y,a:x", "b:y,b:x")
        self.assertFalse(edge("rs", "p.b", body=bad)["complete"])
        typed = BODY["rs"].replace("mut p=", "mut p: Mix =")
        self.assertEqual(edge("rs", "p.a", body=typed)["dependencies"], [1])

    def test_unresolved_shapes(self):
        for ext in BASE:
            for steps, name in (("", "p.missing"), ("touch(p);", "p.a"), ("p.a+=y;", "p.a")):
                with self.subTest(ext=ext, steps=steps, name=name):
                    self.assertFalse(edge(ext, name, steps)["complete"])
        for ext, body in (("cpp", "Mix &q=p;q.a=y;"), ("c", "struct Mix *q=&p;q->a=y;"),
                          ("rs", "let q=&mut p;q.a=y;")):
            self.assertFalse(edge(ext, "p.a", body)["complete"])
        self.assertFalse(edge("rs", "q.a", COPY["rs"], base=BASE["rs"].split("] ")[1])["complete"])
        self.assertFalse(edge("cpp", "p.a", base=BASE["cpp"].replace("int b;", "int b;void set();"))["complete"])
        self.assertFalse(edge("c", "p.a", body=BODY["c"].replace("{x,y}", "{x}"))["complete"])
        self.assertFalse(edge("c", "p.a", base="#define sample 1\n"+BASE["c"])["complete"])
