"""Object identity, offset, ownership transfer, and closed negative answers."""
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Request, region_program
from jstring.review import review
from jstring.review_queue import select
from tests.test_review_contract import record

FACT = "return_region"
QUEUE = "return-region"
NEXT = "int *moveBy(int *p, int n) { return n + p; }\n"
PART = ("int *line(int x, int y) { static int row[3]; int *mark = moveBy(row,x);"
        " int k = 2*y; return mark+k; }")
SRC = NEXT+PART


def options(model,high=1):
    return dict(model=model,minParameter=0,maxParameter=high)


def ask(src=SRC,model="element",file="Line.cpp",high=1):
    a = src.rindex("return ")
    req = Request(file,a,src.index(";",a)+1,FACT,options(model,high))
    return Inspector({file:src}).decide(req).answer["facts"][FACT]


def report(src=SRC,model="automatic",file="Line.cpp"):
    a = src.rindex("return ")
    row = record(file,src,src[a:src.index(";",a)+1])
    return review(None,{file:src.encode()},[row],whole_match=True,facts=FACT,contract=options(model))


class Returns(TestCase):
    def test_same_offset_different_storage(self):
        for path in ("Line.c","Line.cpp"):
            end = ask(file=path)
            self.assertEqual(end["matching"],[3])
            self.assertEqual([r[1] for r in end["positions"]],[0,2,1,3])
            self.assertTrue(select(report(model="element",file=path),QUEUE)[0])
            self.assertFalse(select(report(file=path),QUEUE)[0])
            self.assertEqual(ask(SRC.replace("static ",""),"automatic",path)["matching"],[0,1,2,3])

    def test_two_dependent_choices(self):
        source = ("int *draw(int x, int y) { int arc[2]; static int edge[2];"
                  " int *p = x == y ? arc : edge; return x ? p : &edge[y]; }")
        self.assertEqual(ask(source,"automatic")["matching"],[3])
        self.assertEqual(ask(source)["matching"],[])
        self.assertEqual(ask(source.replace("x ? p","x ? &y"),"automatic")["matching"],[2,3])
        self.assertEqual(ask(source.replace("x ? p","x ? &y[edge]"),"automatic")["matching"],[])

    def test_earlier_invalid_shift_and_lost_helper_storage(self):
        for src in (SRC.replace("mark+k","mark+4-4"),
                    SRC.replace("n + p","&n"), SRC.replace("n + p","&p[8]"),
                    SRC.replace("moveBy(row,x)","missing(row,x)"),
                    SRC.replace("mark+k","row+k+mark"),
                    SRC.replace("int k = 2*y;","int k;"),
                    SRC.replace("int k = 2*y;","int k = 2*y; k++;"),
                    SRC.replace("return mark+k;","return &row[3];"),
                    "#define N 4\n"+SRC):
            with self.subTest(src=src):
                self.assertEqual(ask(src)["comparison"],"unknown")
                self.assertTrue(select(report(src),QUEUE)[0])

    def test_parameter_scope_and_static_objects(self):
        for decl,ret,bit in (("int k;","&k",True),("","&n",True),
                              ("static int k = 0;","&k",False),("","&global",False)):
            src = "int global; int *get(int n) { "+decl+" return "+ret+"; }"
            self.assertEqual(bool(ask(src,"automatic")["matching"]),bit)
        self.assertEqual(ask("int *get(int *p) { return p; }")["comparison"],"unknown")
        self.assertEqual(ask("int *get(void) { static int a[2]; return a+2; }")["matching"],[0])

    def test_only_needed_bodies_lowered_and_budgeted(self):
        src = ("double paint(double x) { return x; }\n"+NEXT+PART+"\n"+PART.replace("line(","band("))
        view = Inspector({"Page.cpp":src})
        sel = "return mark+k;"
        requests = [Request("Page.cpp",a,a+len(sel),FACT,options("element"))
                    for a in (src.index(sel),src.rindex(sel))]
        with patch.object(region_program,"_index",wraps=region_program._index) as index:
            for d in view.decide_many(requests):
                self.assertEqual(len(d.answer["facts"][FACT]["programs"]),2)
            self.assertEqual(index.call_count,1)
        self.assertEqual(ask(high=16)["status"],"exhausted")
        with patch("jstring.return_region.STEPS",3):
            self.assertEqual(ask()["status"],"exhausted")
        with patch("jstring.region_program.OPERATIONS",3):
            self.assertEqual(ask()["status"],"exhausted")

    def test_wrong_coordinates_or_types_do_not_defer(self):
        good = report()
        self.assertFalse(select(good,QUEUE)[0])
        for update in (lambda f:f.update(steps=-1),lambda f:f.update(inputs=True),
             lambda f:f.update(model="element"),lambda f:f["positions"][0].__setitem__(1,False),
             lambda f:f["programs"][0].update(initializers={}),lambda f:f["programs"][1].update(result=False),
             lambda f:f["programs"][0]["instructions"].append(["input",[]]),
             lambda f:f["programs"][0]["instructions"].append(["unknown",2]),
             lambda f:f["regions"][2].update(owner=-1),lambda f:f["regions"][2].update(storage="automatic"),
             lambda f:f["programs"][0]["site"].update(file="other.cpp")):
            changed = deepcopy(good)
            update(changed["items"][0]["after"]["facts"][FACT])
            self.assertTrue(select(changed,QUEUE)[0])
