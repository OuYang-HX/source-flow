"""Direct, caller-sensitive integer paths across ordinary Java classes."""
from copy import deepcopy
import json
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_integer_context import change
from tests.test_review_contract import record


VIEW = "art/View.java"
SHEET = "art/Sheet.java"
BOARD = "app/Board.java"
SCALE = "app/Scale.java"
FACT = "guarded_range"
FILES = {
    VIEW:"package art; class View { static void show(int t){ emit(t); } }",
    SHEET:"package art; public class Sheet { public static void paint(int a,int b){ View.show(b-a); } }",
    BOARD:("package app; import art.Sheet; class Board { static void draw(int x) {"
           "if(x<0) return; Sheet.paint(x,Scale.doubleInk(x)); } }"),
    SCALE:"package app; class Scale { static int doubleInk(int x){ return x*2; } }",
}
TERM = "emit(t)"
OPT = dict(selection="argument",argument=0,helpers="snapshot",callers="snapshot",
           minParameter=-3,maxParameter=5,minAllowed=0,maxAllowed=5)


def ask(files,term=TERM,fact=FACT,opt=OPT):
    start = files[VIEW].index(term)
    return Inspector(files).decide(Request(VIEW,start,start+len(term),fact,opt))


def page(old,new):
    before,after = ({k:v.encode() for k,v in src.items()} for src in (old,new))
    return review(before,after,[record(VIEW,new[VIEW],TERM)],before_records=[record(VIEW,old[VIEW],TERM)],
                  whole_match=True,facts=FACT,contract=OPT)


class JavaReverse(TestCase):
    def test_unchanged_ast_grep_capture_and_caller_only_diff(self):
        from examples import linked_shade as demo
        source = demo.BEFORE[demo.FILE].decode()
        row = record(demo.FILE,source,"emit(2, Ink.shift(x))","shade-selection")
        inner = record(demo.FILE,source,"Ink.shift(x)")
        row["metaVariables"]["single"]["SHADE"] = dict(text=inner["text"],range=inner["range"])
        summary = demo.compare([row])
        self.assertEqual(summary,dict(before=[8,0],after=[9,1],caller="Board.java",helper="Ink.java",
                                      first=dict(input=7,change="added",before=None,after=8)))

    def test_two_frames_keep_argument_pairs_and_report_paths(self):
        f = ask(FILES).answer["facts"][FACT]
        self.assertEqual(f["comparison"],"absent",f.get("reasons"))
        self.assertEqual((f["minimum"],f["maximum"],f["reached"]),(0,5,6))
        self.assertEqual([(s["sourceFile"],s["targetFile"],s["expected"]) for s in f["routes"][0]],
                         [(BOARD,SHEET,2),(SHEET,VIEW,1)])
        self.assertEqual(f["calls"][0]["targetFile"],SCALE)
        self.assertFalse(select(page(FILES,FILES),"guarded-range")[0])
        new = {**FILES,SCALE:FILES[SCALE].replace("x*2","x*2+1")}
        report = page(FILES,new)
        self.assertEqual(change(report)["first"],dict(input=0,change="value",before=0,after=1))
        data = json.loads(context_json(report,queue="range-change"))
        self.assertIn("callerSites",json.dumps(data))

    def test_paths_keep_their_own_domain_holes_and_arguments(self):
        other = "package art; class Print { static void draw(int n){if(n<0){View.show(n-1);}} }"
        both = {**FILES,"art/Print.java":other}
        f = ask(both).answer["facts"][FACT]
        by_file = {r[0]["sourceFile"]:count for r,count in zip(f["routes"],f["reachedByRoute"],strict=True)}
        self.assertEqual((by_file,f["below"],f["minimum"]),({BOARD:6,"art/Print.java":3},3,-4))
        stmt = "if (t < 0) { emit(t); }"
        options = dict(helpers="snapshot",callers="snapshot",property="differs",
                       minParameter=-3,maxParameter=5,operator="<",threshold=0)
        test = {**both,VIEW:both[VIEW].replace(TERM+";",stmt)}
        g = ask(test,stmt,"condition_state",options).answer["facts"]["condition_state"]
        self.assertEqual((g["trueCount"],g["falseCount"],g["mismatches"]),(3,6,0))

    def test_ambiguous_unknown_and_recursive_paths_are_not_dropped(self):
        for new in ({VIEW:FILES[VIEW]},
                    {**FILES,"art/Bad.java":"package art; class Bad { static void q(int x){ missing.show(x); } }"},
                    {**FILES,SHEET:FILES[SHEET].replace("View.show","paint(a,b); View.show")},
                    {**FILES,"art/Bad.java":"package art; class Bad { static void q(int x){ View.show(opaque(x)); } }"},
                    {**FILES,VIEW:FILES[VIEW].replace("static void","private static void")}):
            self.assertEqual(ask(new).reason.value,"unsupported")

    def test_file_chain_replay_and_root_alignment(self):
        base = page(FILES,FILES)
        self.assertFalse(select(base,"range-change")[0])
        for field in ("targetFile","sourceFile","targetName"):
            edited = deepcopy(base)
            f = edited["items"][0]["after"]["facts"][FACT]
            f["routes"][0][0][field] = "wrong" if field!="sourceFile" else "../art/other.java"
            f["evidenceTag"] = digest({k:v for k,v in f.items() if k!="evidenceTag"})
            self.assertTrue(select(edited,"guarded-range")[0])
        renamed = {**FILES,BOARD:FILES[BOARD].replace("draw(","write(")}
        self.assertEqual(select(page(FILES,renamed),"range-change")[1]["retainedByReason"],{"alignment":1})
