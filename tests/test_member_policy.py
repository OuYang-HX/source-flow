from copy import deepcopy
import json
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select

FIELD = "private int tint;"
PATH = "Panel.java"
FACT = "member_policy"
USE = "publicUse"


def sample(methods):
    return "class Panel { " + FIELD + methods + " }"


def hit(src, needle=FIELD, path=PATH):
    start = src.encode().index(needle.encode())
    return dict(file=path, ruleId="member", text=needle, range=dict(
        byteOffset=dict(start=start, end=start+len(needle.encode()))))


def solve(src, name=USE, needle=FIELD, path=PATH):
    mark = hit(src, needle, path)
    span = mark["range"]["byteOffset"]
    request = Request(path, span["start"], span["end"], FACT, dict(model=name))
    return Inspector({path: src}).decide(request).to_dict()


def batch(methods, before=None):
    src = sample(methods)
    old = sample(before) if before else None
    return review({PATH: old.encode()} if old else None, {PATH: src.encode()}, [hit(src)],
                  before_records=[hit(old)] if old else None, whole_match=True,
                  facts=FACT, contract={"model": USE})


class Members(TestCase):
    def test_shortest_and_mixed_receivers(self):
        src = sample("public int first(){return mixed(4);}"
                     "private int mixed(int tint){return this.tint;}"
                     "public int next(){return (tint);}")
        f = solve(src)["answer"]["facts"][FACT]
        self.assertEqual((f["comparison"], f["hops"], f["totals"]), ("present", 1, [3, 1, 2]))
        self.assertEqual(f["route"][0]["method"]["byteOffset"]["start"], src.index("public int next"))
        self.assertNotIn("tint", json.dumps(f))

    def test_direct_calls_and_arguments(self):
        for helper in ("get(tint)", "this.get(this.tint)"):
            src = sample("private int get(int tint){return tint;}public int see(){return " + helper + ";}")
            f = solve(src)["answer"]["facts"][FACT]
            self.assertEqual((f["comparison"], f["hops"]), ("present", 1))
        src = ("struct Sketch {private: int red; int get(int red) {return red;} "
               "public: int view(){return this->get(red);}};")
        f = solve(src, USE, "int red;", "Board.cpp")["answer"]["facts"][FACT]
        self.assertEqual((f["comparison"], f["hops"]), ("present", 1))

    def test_rejections_and_budget(self):
        for methods in ("public int see(){return outside.tint;}",
                        "private int get(){return tint;}public int see(){return get(1);}",
                        "public int get(){return get();}", "public int get(){int tint=1;return tint;}",
                        "public int get(){return 2;}public int get(int x){return tint;}",
                        "public int get(int x){if(x==0)return x;return tint;}"):
            self.assertEqual(solve(sample(methods))["reason"], "unsupported")
        methods = "".join("public void brush%d(){}" % i for i in range(33))
        self.assertEqual(solve(sample(methods))["reason"], "exhausted")
        self.assertEqual(solve(sample(""), "other")["reason"], "invalid_input")

    def test_marker_spelling_and_owner(self):
        src = "class Panel implements java.io.Serializable, java.lang.Cloneable {" + FIELD + "}"
        for model in ("persist", "copy"):
            self.assertEqual(solve(src, model)["answer"]["facts"][FACT]["comparison"], "present")
        for other in (src.replace("java.io.", ""), src.replace("Panel", "java"),
                      src.replace("Panel", "Panel<T>"), src.replace("int tint;", "int tint[];")):
            self.assertEqual(solve(other, "persist", "private int tint[];" if "[]" in other else FIELD)["reason"], "unsupported")
        self.assertEqual(solve("class P {public: int n;};", "copy", "int n;", "P.cpp")["reason"], "unsupported")

    def test_negative_replay_and_paired_changes(self):
        no = "private int get(int tint){return tint;}public int see(){return get(3);}"
        yes = no.replace("return tint;", "return this.tint;")
        for methods, prior, count in ((no, None, 0), (yes, None, 1), (no, yes, 1), (no, no, 0)):
            payload = batch(methods, prior)
            self.assertEqual(len(select(payload, "member-policy")[0]), count)
        clean = batch(no)
        for change in (lambda f: f.update(access="public"), lambda f: f.update(hops=False),
                       lambda f: f.update(methods=[]), lambda f: f.update(markers=["x"]),
                       lambda f: f["methods"][1]["calls"][0].update(target=1),
                       lambda f: f["methods"][1]["calls"][0].update(site={}),
                       lambda f: f["methods"][0].update(uses=[None]),
                       lambda f: f["site"].update(byteOffset={}), lambda f: f.update(totals=[0, 0, 0])):
            message = deepcopy(clean)
            change(message["items"][0]["after"]["facts"][FACT])
            self.assertTrue(select(message, "member-policy")[0])
        context = context_json(batch(yes), queue="member-policy")
        self.assertIn(b'"lines":[1,1]', context)
        self.assertNotIn(b"tint", context)
