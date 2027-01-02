"""An end update changes one list and all of its live aliases."""
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_queue import select
from tests.test_object_writes import ask
from tests.test_review_contract import record
from tests.test_sharing_helpers import ARGS, FACT, CALL, drawing


def observe(src, path="paper.py"):
    point = src.index(CALL)
    req = Request(path, point, point+len(CALL), FACT, ARGS)
    return Inspector({path:src}).decide(req).answer["facts"][FACT]


class ArrayUpdates(TestCase):
    def test_append_and_remove_through_a_different_binding(self):
        source = drawing("def add(dst, row):\n    dst.append(row)", ["alias = b", "add(alias,a[1])"])
        self.assertEqual(observe(source)["relation"], "nested")
        other = source.replace(CALL, f"b.pop()\n    {CALL}")
        self.assertEqual(observe(other)["relation"], "separate")
        rebound = source.replace(CALL, f"b = alias.pop()\n    {CALL}")
        self.assertEqual(observe(rebound)["relation"], "nested")

    def test_append_then_pop_still_has_two_writes(self):
        f = ask(["seal(a)", "edit(a)"], edit="x.append([9])\n    x.pop()")["answer"]["facts"]["object_writes"]
        self.assertEqual(f["matchingWrites"], [0, 1])
        self.assertEqual([w["method"] for w in f["writes"]], ["append", "pop"])
        self.assertEqual([w["index"] for w in f["writes"]], [1, 1])

    def test_self_extension_and_returned_ordinal(self):
        src = drawing("", ["b[1] = a[0]", "b.extend(b)", "b[1] = [8]"])
        self.assertEqual(observe(src)["relation"], "nested")
        src = drawing("", ["rows = [0]", "rows.append(1)", "b[rows.pop()] = a[0]", "b[0] = [9]"])
        self.assertEqual(observe(src)["relation"], "nested")

    def test_ecma_spread_reads_before_later_arguments(self):
        src = """function change(x) { x[0] = [7]; return [9]; }
function draw(){
    let a = [[1]];
    let old = a;
    let b = [...a, change(old)];
    emit(a,b);
}
"""
        self.assertEqual(observe(src,"page.js")["relation"], "separate")
        src = src.replace("[...a, change(old)]", "a.concat(change(old))")
        self.assertEqual(observe(src,"page.js")["relation"], "nested")

    def test_js_push_and_pop_values(self):
        src = """function draw(){
    let a = [[1]];
    let b = [];
    let len = b.push([5], a[0]);
    b[len-1] = [7];
    emit(a,b);
}"""
        self.assertEqual(observe(src,"page.js")["relation"], "separate")
        self.assertEqual(observe(src.replace("b[len-1] = [7]", "b = b.pop()"),"page.js")["relation"], "nested")
        self.assertEqual(observe(src.replace("[7]", "b.pop()"),"page.js")["comparison"], "unknown")

    def test_known_bounds_nested_copies_cycles_and_replay(self):
        for steps, count in ((["a[0] = a", "b = a.copy().copy()"], 1),
                             (["b = a[:1:1]", "b[0] = [5]"], 0),
                             (["b = a[len(a):]"], 0),
                             (["b = [*a]", "b.pop()", "b.pop()"], 0),
                             (["b = []", "b.pop()"], 1)):
            src = drawing("", steps)
            data = review(None, {"paper.py":src.encode()}, [record("paper.py",src,CALL)], whole_match=True,
                          facts=FACT, contract=ARGS)
            self.assertEqual(len(select(data,"object-sharing")[0]), count)

    def test_copy_and_tracked_children_have_independent_histories(self):
        for expr, expected in (("x.copy()", "absent"), ("x.copy()[0]", "present")):
            f = ask(["seal(a)", "edit(a)"], edit="y = "+expr+"\n    y[0] = [8]")["answer"]["facts"]["object_writes"]
            self.assertEqual(f["comparison"], expected)
