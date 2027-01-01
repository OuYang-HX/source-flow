"""Reachable input classes, including observations inside only one branch."""
from copy import deepcopy
import json
from unittest import TestCase
from jstring import Inspector, Request
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_review_contract import record
from tests.test_storage_branches import COUNTED, SHARING


def examples():
    yield "py", ("def draw(left: bool, right: bool):\n    a=[2,5,6,0]\n"
                 "    if left and not right:\n        a[2]=0\n    emit(a,a[0])\n")
    for ext,head,value,tail in (
        ("java","class Panel { static void draw(boolean left,boolean right)",
         "int[] a=new int[]{2,5,6,0}","}"),
        ("js","function draw(left,right)","let a=[2,5,6,0]",""),
        ("rs","fn draw(left: bool, right: bool)","let mut a=[2,5,6,0]",""),
        ("go","package draw\nfunc paint(left bool,right bool)","a:=[4]int{2,5,6,0}",""),
        ("c","void draw(_Bool left,_Bool right)","int a[4]={2,5,6,0}",""),
        ("cpp","void draw(bool left,bool right)","int a[4]={2,5,6,0}",""),
        *((ext,"function draw(left: boolean,right: boolean): void","let a: number[]=[2,5,6,0]","")
          for ext in ("ts","tsx","ets"))):
        cond = "left && !right" if ext in ("rs","go") else "(left && !right)"
        yield ext,head+" { "+value+"; if "+cond+" { a[2]=0; }\n emit(a,a[0]); }"+tail


def counts(path,src):
    start = src.encode().index(b"emit(")+5
    return Inspector({path:src}).decide(
        Request(path,start,start+1,"sequence_boundary",dict(COUNTED,branches="booleans")))


def paired(src,options=SHARING,term="emit(a,b)",fact="object_sharing"):
    path = "strip.py"
    start = src.encode().index(b"emit(")
    start += 5 if term=="a" else 0
    return review(None,{path:src.encode()},[record(path,src,term,start=start)],facts=fact,
                  contract=options,whole_match=True)


class StoragePaths(TestCase):
    def test_compound_boolean_count_in_ten_syntaxes(self):
        for ext,src in examples():
            with self.subTest(ext=ext):
                result = counts("Panel."+ext,src)
                f = result.answer["facts"]["sequence_boundary"]
                self.assertEqual((f.get("inputCount"),f.get("matchingRows")),(4,[1]),f.get("reasons"))
                self.assertEqual(f["tests"][0]["taken"],2)

    def test_nested_else_only_admits_the_matching_arm(self):
        src = """def draw(flag,side):
    a=[1]
    b=[2]
    if flag == 0:
        b=a
    else:
        if side != 0:
            emit(a,b)
"""
        report = paired(src)
        f = report["items"][0]["after"]["facts"]["object_sharing"]
        self.assertEqual((f["reachedRows"],f["matchingRows"]),([3],[]))
        self.assertFalse(select(report,"object-sharing")[0])
        self.assertFalse(select(json.loads(json.dumps(report)),"object-sharing")[0])
        for change in ("coverage","condition","branch","mask","model","evidence"):
            other = deepcopy(report)
            g = other["items"][0]["after"]["facts"]["object_sharing"]
            if change=="coverage":
                g["cases"].clear()
            elif change=="condition":
                g["tests"][0]["formula"] = ["input",0]
            elif change=="branch":
                g["guard"][0] *= -1
            elif change=="mask":
                g["tests"][1]["taken"] ^= 4
            elif change=="model":
                g["inputCount"] = 2
            else:
                g["cases"][0]["proof"]["shared"] = [0]
            g["evidenceTag"] = digest({k:v for k,v in g.items() if k!="evidenceTag"})
            self.assertTrue(select(other,"object-sharing")[0],change)

    def test_any_unknown_reaching_row_blocks_deferral(self):
        src = """def draw(left, right):
    a=[2,4,7,0]
    if left or right:
        a[2]=0
    if right or left:
        a[0]=1
    emit(a,a[0])
"""
        options = dict(COUNTED,branches="booleans")
        good = paired(src,options,"a","sequence_boundary")
        self.assertFalse(select(good,"sequence-boundary")[0])
        for expr in ("right","missing","right or mix()"):
            other = paired(src.replace("right or left",expr),options,"a","sequence_boundary")
            self.assertTrue(select(other,"sequence-boundary")[0])
        other = paired(src.replace("right or left","right"),options,"a","sequence_boundary")
        data = json.loads(context_json(other,queue="sequence-boundary"))
        brief = data["items"][0]["after"]["facts"]["sequence_boundary"]
        self.assertEqual((brief["matchingRows"],brief["testLines"]),([1],[3,5]))
        self.assertNotIn("cases",brief)

    def test_budget_and_unreachable_position(self):
        src = """def draw(f):
    a=[1,8,0]
    if f:
        if not f:
            emit(a,a[0])
"""
        self.assertEqual(counts("page.py",src).reason.value,"unsupported")
        self.assertEqual(counts("page.py",src.replace("draw(f)","draw(f,g,h,i,j)")).reason.value,"exhausted")

    def test_early_returns_remove_only_rows_that_exit(self):
        source = """def draw(flag,other):
    a=[1]
    b=[2]
    if flag != 0:
        b=a
    if flag != 0:
        return
    if other == 0:
        return
    emit(a,b)
"""
        report = paired(source)
        f = report["items"][0]["after"]["facts"]["object_sharing"]
        self.assertEqual(f["reachedRows"],[2])
        self.assertFalse(select(report,"object-sharing")[0])
        f["exits"].pop()
        f["evidenceTag"] = digest({k:v for k,v in f.items() if k!="evidenceTag"})
        self.assertTrue(select(report,"object-sharing")[0])

    def test_unbraced_return_is_a_guard(self):
        src = """class Panel {
    static void draw(boolean flag) {
        int[] a=new int[]{2,4,5,0};
        if (flag) return;
        if (flag) { a[2]=0; }
        emit(a,a[0]);
    }
}"""
        f = counts("Panel.java",src).answer["facts"]["sequence_boundary"]
        self.assertEqual((f["reachedRows"],f["matchingRows"]),([0],[]))
