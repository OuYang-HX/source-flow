"""Static integer helpers from independently supplied Java source files."""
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


PATH = "art/Panel.java"
ENTRY = "package art; import tones.Hue; class Panel { static void draw(int x) { emit(Hue.gain(x)); } }"
SITE = "Hue.gain(x)"
HELPER = "package tones; public class Hue { public static int gain(int x) { return x+1; } }"
FILES = {PATH:ENTRY, "tones/Hue.java":HELPER}
POLICY = dict(selection="capture",helpers="snapshot",minParameter=0,maxParameter=4,minAllowed=0,maxAllowed=5)


def ask(files,site=SITE,policy=POLICY,fact="guarded_range"):
    offset = files[PATH].encode().index(site.encode())
    return Inspector(files).decide(Request(PATH,offset,offset+len(site.encode()),fact,policy))


def compare(files,after,selection=SITE,policy=POLICY,fact="guarded_range"):
    base,head = ({k:v.encode() for k,v in src.items()} for src in (files,after))
    return review(base,head,[record(PATH,after[PATH],selection)],
                  before_records=[record(PATH,files[PATH],selection)],whole_match=True,
                  facts=fact,contract=policy)


class JavaSnapshotHelpers(TestCase):
    def test_nested_helpers_use_their_own_package_and_private_local_method(self):
        wrapped = HELPER.replace("return x+1;","return shift(Level.pick(x));").replace(
            "} }","} private static int shift(int n) { return n+1; } }")
        files = {PATH:ENTRY,"tones/Hue.java":wrapped,
                 "tones/Level.java":"package tones; class Level { static int pick(int n){return n*2;} }",
                 "art/Level.java":"package art; class Level { static int pick(int n){return 4;} }"}
        f = ask(files).answer["facts"]["guarded_range"]
        self.assertEqual(f["comparison"],"present",f.get("reasons"))
        self.assertEqual((f["minimum"],f["maximum"],f["above"]),(1,9,2))
        self.assertCountEqual([(c["sourceFile"],c["targetFile"]) for c in f["calls"]],
                              [(PATH,"tones/Hue.java"),("tones/Hue.java","tones/Hue.java"),
                               ("tones/Hue.java","tones/Level.java")])
        self.assertFalse(select(compare(files,files),"range-change")[0])

    def test_only_the_auxiliary_file_changes(self):
        new = {**FILES,"tones/Hue.java":HELPER.replace("x+1","x+2")}
        page = compare(FILES,new)
        self.assertEqual(change(page)["first"],dict(input=0,change="value",before=1,after=2))
        self.assertTrue(select(page,"guarded-range")[0])
        compact = json.loads(context_json(page,queue="range-change"))
        self.assertIn("tones/Hue.java",json.dumps(compact))
        self.assertIn("helperSites",json.dumps(compact))
        same = {**FILES,"tones/Hue.java":HELPER.replace("x+1","1+x")}
        self.assertFalse(select(compare(FILES,same),"range-change")[0])
        self.assertTrue(select(compare(FILES,{PATH:ENTRY}),"range-change")[0])

    def test_guard_propagates_and_queue_replays_foreign_file_edges(self):
        stmt = "if (Hue.gain(x) < 5) { emit(x); }"
        files = {**FILES,PATH:ENTRY.replace("emit(Hue.gain(x));",stmt)}
        opt = dict(property="differs",operator="<",threshold=4,minParameter=-3,maxParameter=8,
                   helpers="snapshot")
        f = ask(files,stmt,opt,"condition_state").answer["facts"]["condition_state"]
        self.assertEqual(f["comparison"],"absent",f.get("reasons"))
        page = compare(files,files,stmt,opt,"condition_state")
        self.assertFalse(select(page,"condition-state")[0])
        for field in ("sourceFile","targetFile"):
            bad = deepcopy(page)
            f = bad["items"][0]["after"]["facts"]["condition_state"]
            f["calls"][0][field] = "other.java"
            f["evidenceTag"] = digest({k:v for k,v in f.items() if k!="evidenceTag"})
            self.assertTrue(select(bad,"condition-state")[0])

    def test_ambiguous_or_unavailable_declarations_remain_unknown(self):
        for files in ({PATH:ENTRY}, {**FILES,"other/Hue.java":HELPER},
                      {**FILES,PATH:ENTRY.replace("emit(","int Hue=1; emit(")},
                      {**FILES,PATH:ENTRY.replace("tones.Hue","tones.*")},
                      {**FILES,"tones/Hue.java":HELPER.replace("public static","private static")},
                      {**FILES,"tones/Hue.java":HELPER.replace("public static","public")},
                      {**FILES,"tones/Hue.java":HELPER.replace("x+1","gain(x)")},
                      {**FILES,"tones/Hue.java":HELPER.replace("public static","static int a=0; public static")},
                      {**FILES,"tones/Hue.java":HELPER.replace("} }","} static int gain(){return 1;} }")}):
            with self.subTest(files=files):
                self.assertEqual(ask(files).reason.value,"unsupported")
        self.assertEqual(ask(FILES,policy=dict(POLICY,helpers="locals")).reason.value,"unsupported")
        self.assertEqual(ask(FILES,policy=dict(POLICY,callers="locals")).reason.value,"invalid_input")
