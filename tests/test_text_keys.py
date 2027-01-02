"""Evidence for same-arrival text keys excludes original argument strings."""
import json
from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_review_contract import record
from tests.test_text_keys_languages import CALL, FACT, OPTIONS, drawings


QUEUE = "argument-uniqueness"
PANEL = "Panel.py"
OBS = 'ribbon(a, "color", b, "paint")'


def inspect(src, selected=OBS, path=PANEL, **options):
    start = src.encode().index(selected.encode())
    req = Request(path,start,start+len(selected.encode()),FACT,dict(OPTIONS,**options))
    return Inspector({path:src}).decide(req)


def paired(before,after):
    p,old = next(drawings(before))
    _,new = next(drawings(after))
    return review({p:old.encode()},{p:new.encode()},[record(p,new,CALL)],
                  before_records=[record(p,old,CALL)],whole_match=True,facts=FACT,contract=OPTIONS)


class TextKeys(TestCase):
    def test_identical_text_built_with_a_local_helper(self):
        src = """class Sheet {
    static String label(String x) { String y = "zero_" + x; return y; }
    static void draw(boolean day) {
        String a = label(day ? "sun" : "moon");
        String b = "zero_sun";
        Canvas.ribbon(a, "color", b, "paint");
    }
}"""
        f = inspect(src,"Canvas."+OBS,"Sheet.java",receiver="qualified").answer["facts"][FACT]
        self.assertEqual(f["comparison"],"present",f.get("reasons"))
        self.assertEqual(f["firstCollision"],dict(inputs=[True],positions=[0,2]))
        self.assertEqual(f["classes"],[[0,1],[0,0]])
        for literal in ("zero_", "sun", "moon", "color"):
            self.assertNotIn(literal,json.dumps(f))

    def test_early_exit_and_a_nested_decision(self):
        src = """def paint(skip,day):
    if skip:
        return
    a = "night"
    b = "morning" if day else "night"
    """ + OBS
        f = inspect(src).answer["facts"][FACT]
        self.assertEqual(f["comparison"],"present",f.get("reasons"))
        self.assertEqual(f["classes"],[[0,0],None,[0,1],None])
        self.assertEqual(f["firstCollision"]["inputs"],[False,False])
        self.assertEqual((f["total"],f["reached"],f["notReached"],f["collisions"]),(4,2,2,1))

    def test_missing_choices_or_unresolved_payload_stay_unknown(self):
        src = 'def paint(day):\n    a = "sun"\n    b = "moon"\n    '
        for code,call in ((src,OBS.replace('"color"','shade(day)')),
                          (src,OBS.replace('"color"','day')),
                          (src+'if day or not day:\n        return\n    ',OBS)):
            with self.subTest(code=code,call=call):
                self.assertEqual(inspect(code+call,call).reason.value,"unsupported")

    def test_multikey_reporting_and_no_recovery_of_equalities_across_calls(self):
        call = 'ribbon(a,b,c)'
        src = """def paint(day):
    a = "a" if day else "b"
    b = a
    c = "a"
    """+call
        f = inspect(src,call,arity=3,positions=[0,1,2]).answer["facts"][FACT]
        self.assertEqual(f["classes"],[[0,0,1],[0,0,0]])
        self.assertEqual([q["count"] for q in f["pairCounts"]],[2,1,1])
        self.assertEqual(f["collisions"],2)

    def test_partial_or_inconsistent_replay_stays_in_the_queue(self):
        original = paired("blue","blue")
        self.assertFalse(select(original,QUEUE)[0])
        self.assertTrue(select(paired("blue","red"),QUEUE)[0])
        for field,value in (("classes",[[0,1]]),("classes",[[0,1],[0,2]]),("classes",[[0,0],[0,1]]),
                            ("arguments",[]),("parameters",[]),("owner",{}),("pairCounts",[])):
            with self.subTest(field=field):
                page = deepcopy(original)
                f = page["items"][0]["after"]["facts"][FACT]
                f[field] = value
                f["evidenceTag"] = digest({k:v for k,v in f.items() if k!="evidenceTag"})
                self.assertTrue(select(page,QUEUE)[0])

    def test_explicit_text_prototype_shape(self):
        file,src = next((p,s) for p,s in drawings("blue") if p.endswith(".c"))
        head = "void ribbon(const char *, const char *, const char *, const char *);\n"
        self.assertEqual(inspect(head+src,CALL,file).answer["facts"][FACT]["comparison"],"absent")
        self.assertEqual(inspect(head.replace("const char *","int",1)+src,CALL,file).reason.value,"unsupported")
