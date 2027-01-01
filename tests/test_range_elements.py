"""Index values before the lookup, with locally proven storage size."""
from copy import deepcopy
from unittest import TestCase
from jstring.review import review
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_guarded_range import ask, FACT
from tests.test_review_contract import record


INDEX = dict(selection="element",minParameter=-10,maxParameter=12)
PATH = "Shade.py"


def paint(lines):
    return "def paint(t):\n    "+"\n    ".join(lines)+"\n"


class RangeElements(TestCase):
    def test_rebound_sequence_and_shift(self):
        src = paint(["pos=t+2","a=[2,6,3]","b=a","c=b","if pos < 4 and pos >= 0:","    emit(9, c[pos])"])
        f = ask(src,"c[pos]",INDEX,PATH).answer["facts"][FACT]
        self.assertEqual(f["comparison"],"present",f.get("reasons"))
        self.assertEqual((f["extent"],f["reached"],f["above"],f["argumentIndex"]),(3,4,1,1))
        self.assertEqual(len(f["bindingSites"]),3)

    def test_negative_index_is_outside_this_explicit_convention(self):
        src = paint(["a=[3,2]","if t == -1:","    emit(a[t])"])
        f = ask(src,"a[t]",INDEX,PATH).answer["facts"][FACT]
        self.assertEqual((f["comparison"],f["below"]),("present",1))

    def test_combined_callers_and_numeric_helper(self):
        src = """class Shade {
            static int turn(int x) { return 2 - x; }
            static void panel(int i) {
                int[] a = {7,4,2};
                int[] b = a;
                emit(b[turn(i)]);
            }
            static void draw(int x) {
                if (x >= 1 && x <= 3) { panel(x - 1); }
            }
        }"""
        policy = dict(INDEX,callers="locals",helpers="locals")
        f = ask(src,"b[turn(i)]",policy).answer["facts"][FACT]
        self.assertEqual(f["comparison"],"absent",f.get("reasons"))
        self.assertEqual((f["extent"],f["reached"],f["maximum"]),(3,3,2))

    def test_unsupported_writes_aliases_and_sizes(self):
        for prefix in ([],["a=[]"],["a=t"],["a=[2,5]","a[0]=2"],["a=[2,5]","clear(a)"],
                       ["a=[2,5]","a=[2]"],["a=[2,3]","b=a","b[1]=4"]):
            with self.subTest(prefix=prefix):
                src = paint(prefix+["emit(a[t])"])
                self.assertEqual(ask(src,"a[t]",INDEX,PATH).answer["facts"][FACT]["comparison"],"unknown")
        src = "void draw(int x) {int a[5]={1,2}; emit(a[x]);}"
        self.assertEqual(ask(src,"a[x]",INDEX,"p.c").reason.value,"unsupported")

    def test_extent_does_not_come_from_the_contract(self):
        src = paint(["a=[2,4]","emit(a[t])"])
        for opt in (dict(INDEX,minAllowed=0,maxAllowed=1),dict(INDEX,argument=0),dict(INDEX,extent=2)):
            self.assertEqual(ask(src,"a[t]",opt,PATH).reason.value,"invalid_input")

    def test_replay_keeps_inconsistent_array_evidence(self):
        src = paint(["a=[9,5,6]","b=a","if t >= 0 and t <= 2:","    emit(b[t])"])
        data = review(None,{PATH:src.encode()},[record(PATH,src,"b[t]")],captures="X",
                      facts=FACT,contract=INDEX)
        self.assertFalse(select(data,"guarded-range")[0])
        for change in ("length","declaration","bindings","index","cast","target","values"):
            page = deepcopy(data)
            f = page["items"][0]["after"]["facts"][FACT]
            if change=="length":
                f["extent"] = 4
            elif change=="declaration":
                f["declaration"] = f["callSite"]
            elif change=="bindings":
                f["bindingSites"].reverse()
            elif change=="index":
                f["indexSite"] = f["baseSite"]
            elif change=="target":
                f["baseSite"] = f["indexSite"]
            elif change=="cast":
                f["beforeUsize"] = True
            else:
                f["initializers"].reverse()
            f["evidenceTag"] = digest({k:v for k,v in f.items() if k!="evidenceTag"})
            self.assertTrue(select(page,"guarded-range")[0],change)
