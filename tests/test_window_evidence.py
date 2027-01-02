"""Nested windows, native unit boundaries and replay on both sides."""
from copy import deepcopy
import json
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_review_contract import record


FACT, QUEUE, OBS = "text_window", "text-window", "emit(title)"
OPTIONS = dict(expect="complete",argument=0)
PAGE = """def draw():
    word = "privateword"
    title = word[:len(word)]
    emit(title)
"""


def answer(src, ext, term, options=OPTIONS):
    path = "Page." + ext
    start = src.encode().rindex(term.encode())
    return Inspector({path:src}).decide(Request(path,start,start+len(term.encode()),FACT,options)).to_dict()


def projection(src, ext, term, **options):
    return answer(src, ext, term, dict(OPTIONS,**options))["answer"]["facts"][FACT]


def pair(other):
    path = "Page.py"
    return review({path:PAGE.encode()}, {path:other.encode()}, [record(path,other,OBS)],
                  before_records=[record(path,PAGE,OBS)], facts=FACT, whole_match=True, contract=OPTIONS)


class WindowEvidence(TestCase):
    def test_truncation_survives_rebinding_and_concatenation(self):
        src = """def draw():
    a = "blue"
    a = a[1:4]
    b = a[:2] + "!"
    emit(b)
"""
        f = projection(src, "py", "emit(b)")
        self.assertEqual((f["originalLength"],f["resultLength"],f["omittedUnits"]), (5,3,2))
        self.assertEqual([(c["start"],c["end"]) for c in f["cuts"]], [(1,4),(0,2)])
        self.assertEqual(projection(src,"py","emit(b)",expect="whole-characters")["comparison"], "absent")

    def test_character_boundary_and_zero_length(self):
        src = """function draw(){let a="🟣x";emit(a.slice(0,1));}"""
        call = "emit(a.slice(0,1))"
        for n, expected in ((0,"absent"),(1,"present"),(2,"absent"),(3,"absent")):
            arg = call.replace(",1",f",{n}")
            f = projection(src.replace(call,arg),"js",arg,expect="whole-characters")
            self.assertEqual(f["comparison"],expected)
        for fn, size in (("slice",0),("substring",2)):
            arg = f"emit(a.{fn}(3,1))"
            self.assertEqual(projection(src.replace(call,arg),"js",arg)["resultLength"],size)

    def test_hard_boundaries_and_shadowing(self):
        delayed = PAGE + "    len = word\n"
        self.assertEqual(answer(delayed,"py",OBS)["reason"], "unsupported")
        phrase = "emit(a.substring(1,0))"
        java = "class Page{static void p(){String a=\"x\";"+phrase+";}}"
        self.assertEqual(answer(java,"java",phrase)["reason"], "unsupported")
        self.assertEqual(answer(PAGE, "py", OBS, dict(OPTIONS, argument=True))["reason"], "invalid_input")
        self.assertEqual(answer(PAGE, "py", OBS, dict(OPTIONS, prefix="a.b"))["reason"], "invalid_input")
        self.assertEqual(answer(PAGE, "py", OBS, dict(expect="complete",dialect="postgres"))["reason"], "invalid_input")

    def test_sql_offset_and_count_are_independent(self):
        term = "substr('it''s',2,2)"
        f = answer("SELECT "+term+";", "sql",term, dict(expect="complete", dialect="sqlite"))["answer"]["facts"][FACT]
        self.assertEqual((f["originalLength"], f["resultLength"]), (4,2))
        self.assertEqual(f["cuts"][0]["start"], 1)

    def test_context_limits_to_locations_and_counts(self):
        report = pair(PAGE.replace("len(word)", "len(word)-1"))
        data = context_json(report,queue=QUEUE,explain_origins=True)
        self.assertNotIn(b"privateword", data)
        self.assertNotIn(b"widths", data)
        summary = json.loads(data)["items"][0]["after"]["facts"][FACT]
        self.assertEqual(summary["omittedUnits"],1)
        self.assertEqual(summary["originPaths"]["paths"][0]["hops"][-1]["role"],"literal")

    def test_replay_rejects_altered_counts_and_references(self):
        base = pair(PAGE.replace("len(word)", "11"))
        self.assertFalse(select(base,QUEUE)[0])
        for edit in (lambda f:f.update(originalLength=0), lambda f:f.update(omittedUnits=False),
                     lambda f:f["arguments"].clear(), lambda f:f["nodes"][0]["widths"].append(9),
                     lambda f:f["cuts"].clear(), lambda f:f["nodes"][-1].update(source=f["root"])):
            report = deepcopy(base)
            f = report["items"][0]["after"]["facts"][FACT]
            edit(f)
            f["evidenceTag"] = digest({k:v for k,v in f.items() if k!="evidenceTag"})
            self.assertTrue(select(report,QUEUE)[0])
