from copy import deepcopy
from unittest import TestCase

from jstring import Inspector
from jstring.review_queue import select
from tests.test_argument_dependency import FACT, QUEUE, fact, review_page
from tests.test_return_dependency import query

FIELDS = dict(storage="fields", outputMask=1)
READ = """def sketch(x, y):
    a = {'tint': x, 'line': y}
    b = a
    b['tint'] = y
    draw(a['tint'])
"""


def returned(file, header, expr, ending=";"):
    stmt = "return " + expr + ending
    code = header + stmt + ("}}" if file.endswith(".java") else "}")
    q = query(code, file, stmt, entry="sketch", storage="fields")
    return Inspector({file: code}).decide(q).to_dict()["answer"]["facts"][FACT]


class Fields(TestCase):
    def test_alias_copy_and_record_snapshot(self):
        data = fact(READ, **FIELDS)
        self.assertEqual(data["dependencies"], [2], data)
        self.assertNotIn("tint", str(data))
        for stmt, expected in (("b['line'] = x", [1]), ("b = {'tint': y}", [1]),
                               ("b['tint'] = a['tint'] + y", [3]), ("b['tint'] = 0", [0])):
            self.assertEqual(fact(READ.replace("b['tint'] = y", stmt), **FIELDS)["dependencies"], expected)
        self.assertEqual(fact(READ, outputMask=1, storage="indexed")["comparison"], "unknown")
        saved = READ.replace("b = a", "v = a['tint']\n    b = a").replace("draw(a['tint'])", "draw(v)")
        self.assertEqual(fact(saved, **FIELDS)["dependencies"], [1])

    def test_dynamic_and_escape(self):
        for edit in ("b[y] = 0", "b['tint'] += y", "send(b)", "b['tint'] = a",
                     "if y: b['tint'] = 9", "b['tint'] = f(y)", "del b['tint']"):
            data = fact(READ.replace("b['tint'] = y", edit), **FIELDS)
            self.assertEqual(data["comparison"], "unknown", edit)
        self.assertEqual(fact(READ.replace("draw(a['tint'])", "draw(a['absent'])"), **FIELDS)["comparison"], "unknown")

    def test_ordinary_java_class_only(self):
        code = "class Pen {int shade;} class P {int sketch(int x,int y){Pen a=new Pen();a.shade=x;Pen b=a;b.shade=y;"
        data = returned("P.java", code, "a.shade")
        self.assertEqual(data["dependencies"], [2], data)
        for field in ("static int shade;", "int shade=8;", "int shade; Pen(){}", "int shade; int run(){return 1;}"):
            self.assertEqual(returned("P.java", code.replace("int shade;", field), "a.shade")["comparison"], "unknown")
        self.assertEqual(returned("P.java", code.split("a.shade")[0], "a.shade")["comparison"], "unknown")

    def test_go_js_mapping(self):
        h = 'package p\nfunc sketch(x int,y int)int{a:=map[string]int{"ink":x};b:=a;b["ink"]=y;'
        data = returned("p.go", h, 'a["ink"]', "")
        self.assertEqual(data["dependencies"], [2], data)
        h = "function sketch(x,y){const a={ink:x}; const b=a; b.ink=y;"
        self.assertEqual(returned("p.js", h, 'a["ink"]')["dependencies"], [2])
        for init in ("{[x]:0}", "{ink:x,...y}", "{get ink(){return x;}}", "{__proto__:x, ink:y}"):
            self.assertEqual(returned("p.js", h.replace("{ink:x}", init), "a.ink")["comparison"], "unknown")

    def test_missing_proof_prevents_filtering(self):
        original = review_page(READ, **FIELDS)
        self.assertFalse(select(original, QUEUE)[0])
        for damage in (lambda f: f.pop("storage"), lambda f: f["nodes"][0].pop("member"),
                       lambda f: f["nodes"][0]["edges"][0]["definition"].update(file="other.py")):
            page = deepcopy(original)
            damage(page["items"][0]["after"]["facts"][FACT])
            self.assertTrue(select(page, QUEUE)[0])
