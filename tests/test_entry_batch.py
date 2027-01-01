"""A route may be shared, but a selected operation and a receipt may not."""
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Request, call_contexts, entry_use
from tests.test_entry_use import OPTIONS

PATH = "Page.java"
JAVA = """class Page {
    void paint() { sheet(); }
    void rest() {}
    void sheet() { draw(); }
    void draw() { new java.awt.Point(); new java.awt.Rectangle(); java.lang.Math.abs(1); }
}
"""


def request(file,source,selected,options):
    start = source.encode().rindex(selected.encode())
    return Request(file,start,start+len(selected),"call_contexts",options)


class EntryBatch(TestCase):
    def check(self,file,source,questions):
        queries = [request(file,source,*pair) for pair in questions]
        original = Inspector({file:source})
        separate = [original.decide(q).to_dict() for q in queries]
        batch = Inspector({file:source}).decide_many(queries)
        self.assertEqual([v.to_dict() for v in batch],separate)
        return batch

    def test_check_every_operation_and_detach_every_frame(self):
        ops = [("new java.awt.Point()",OPTIONS),("new java.awt.Rectangle()",OPTIONS),
               ("java.lang.Math.abs(1)",dict(OPTIONS,ownerType="java.lang.Math",operation="round"))]
        queries = [request(PATH,JAVA,*pair) for pair in ops]
        with patch.object(entry_use,"explore",wraps=entry_use.explore) as walk:
            answers = Inspector({PATH:JAVA}).decide_many(queries)
            self.assertEqual(walk.call_count,1)
        rows = [r.answer["facts"]["call_contexts"] for r in answers]
        self.assertEqual([r["comparison"] for r in rows],["present","absent","absent"])
        rows[0]["frames"][0]["parents"].clear()
        self.assertEqual(len(rows[1]["frames"][0]["parents"]),1)
        self.check(PATH,JAVA,ops)

    def test_entry_changes_invalid_contracts_and_scope(self):
        point = "new java.awt.Point()"
        entries = [OPTIONS,dict(OPTIONS,entry="rest"),dict(OPTIONS,ownerType="Point"),
                   dict(OPTIONS,receiver="other"),dict(OPTIONS,entry="draw"),OPTIONS]
        batch = self.check(PATH,JAVA,[(point,c) for c in entries])
        self.assertEqual([d.reason.value for d in batch],
                         ["solved","solved","invalid_input","invalid_input","solved","solved"])
        self.assertEqual([batch[i].answer["facts"]["call_contexts"]["hops"] for i in (0,1,4)],[2,None,0])

    def test_same_caller_with_different_callees_and_entry(self):
        text = ("def mark(x): pass\ndef finish(x): pass\ndef panel(x):\n"
                "    mark(x)\n    finish(0)\n    absent(1)\n"
                "def tick(): panel(3)\ndef other(): pass\n")
        opt = dict(model="entry",entry="tick")
        jobs = [("mark(x)",opt),("finish(0)",opt),("absent(1)",opt),
                ("finish(0)",dict(opt,entry="other")),("mark(x)",dict(opt,model="reentry"))]
        rows = self.check("sketch.py",text,jobs)
        self.assertEqual(rows[2].reason.value,"unsupported")
        self.assertEqual(rows[3].answer["facts"]["call_contexts"]["comparison"],"absent")

    def test_count_only_one_predecessor_walk(self):
        src = "def end(n): pass\ndef line():\n    end(1)\n    end(2)\ndef paint(): line()\n"
        calls = [request("art.py",src,f"end({i})",dict(model="entry",entry="paint")) for i in (1,2)]
        original = call_contexts._Paths.route
        with patch.object(call_contexts._Paths,"route",autospec=True,side_effect=original) as route:
            ordered = Inspector({"art.py":src}).decide_many(calls)
            self.assertEqual(route.call_count,1)
        points = [r.answer["facts"]["call_contexts"]["evidence"][0]["calls"] for r in ordered]
        self.assertEqual([p[-1]["line"] for p in points],[3,4])
        points[0][0]["byteOffset"].clear()
        self.assertNotEqual(points[1][0]["byteOffset"],{})
