from copy import deepcopy
from unittest import TestCase

from jstring import Inspector
from jstring.review_queue import select
from tests.test_argument_dependency import FACT, QUEUE, ask, fact, review_page
from tests.test_return_dependency import query

CELLS = dict(storage="indexed", outputMask=1)
READ = """def sketch(x, y):
    a = [x, 0]
    b = a
    b[0] = y
    draw(a[0])
"""


def returned(file, header, expr, ending=";"):
    stmt = f"return {expr}{ending}"
    src = header + stmt + ("}}" if file.endswith(".java") else "}")
    q = query(src, file, stmt, entry="sketch", storage="indexed")
    return Inspector({file: src}).decide(q).to_dict()["answer"]["facts"][FACT]


class LocalCells(TestCase):
    def test_alias_storage_and_snapshot_reads(self):
        data = fact(READ, **CELLS)
        self.assertEqual(data["dependencies"], [2], data)
        self.assertEqual(fact(READ, outputMask=1)["comparison"], "unknown")
        self.assertFalse(select(review_page(READ, **CELLS), QUEUE)[0])
        for stmt, dep in (("b = [0, 0]", [1]), ("b[0] = a[0] + y", [3]),
                          ("b[1] = y", [1]), ("a[0] = 9", [0])):
            self.assertEqual(fact(READ.replace("b[0] = y", stmt), **CELLS)["dependencies"], dep)
        old = READ.replace("b = a", "v = a[0]\n    b = a").replace("draw(a[0])", "draw(v)")
        self.assertEqual(fact(old, **CELLS)["dependencies"], [1])

    def test_cross_procedure_and_guarded_read(self):
        src = READ.replace("draw(a[0])", "tile(a[0])") + "def tile(v): draw(v)\n"
        self.assertEqual(fact(src, **CELLS)["dependencies"], [2])
        changed = READ.replace("b[0] = y", "if y: b[0] = 9")
        self.assertEqual(fact(changed, **CELLS)["comparison"], "unknown")

    def test_escape_dynamic_index_and_out_of_range(self):
        for changed in ("b[y] = 0", "b[2] = y", "b[0] += y", "b[0] = f()",
                        "del b[0]", "send(b)", "b[0] = a", "b[0] = a[-1]"):
            self.assertEqual(fact(READ.replace("b[0] = y", changed), **CELLS)["comparison"], "unknown", changed)
        self.assertEqual(fact(READ.replace("a[0])", "a[2])"), **CELLS)["comparison"], "unknown")
        self.assertEqual(fact(READ.replace("draw(a[0])", "draw(other(a), a[0])"),
                              storage="indexed", outputMask=2)["comparison"], "unknown")
        self.assertEqual(ask(READ, storage="lists")["reason"], "invalid_input")

    def test_java_and_js_fresh_storage(self):
        header = "class P { int sketch(int x, int y){int[] a=new int[2];"
        self.assertEqual(returned("P.java", header, "a[0]")["dependencies"], [0])
        self.assertEqual(returned("P.java", header.replace("[2]", "[x]"), "a.length")["dependencies"], [1])
        self.assertEqual(returned("P.java", header.replace("[2]", "[x]"), "a[0]")["comparison"], "unknown")
        js = "function sketch(x,y){let a=[x,y]; const b=a; b[0]=y;"
        self.assertEqual(returned("p.js", js, "a[0]")["dependencies"], [2])
        for effect in ("delete b[0]", "let v = delete b[0]", "b[0]++", "b.splice(0,1)"):
            self.assertEqual(returned("p.js", js.replace("b[0]=y", effect), "a[0]")["comparison"], "unknown")
        for expr in ("[x,,y]", "[...x,y]", "[,y]", "[x,,]"):
            self.assertEqual(returned("p.js", js.replace("[x,y]", expr), "a[0]")["comparison"], "unknown")

    def test_queue_refuses_missing_storage_proof(self):
        report = review_page(READ, **CELLS)
        for damage in (lambda f: f.pop("storage"), lambda f: f["nodes"][0].pop("receiver"),
                       lambda f: f["nodes"][0]["edges"][0].pop("definition")):
            copy = deepcopy(report)
            damage(copy["items"][0]["after"]["facts"][FACT])
            self.assertTrue(select(copy, QUEUE)[0])
