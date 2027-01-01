"""Cross-file type identity, missing sources and bounded projection evidence."""
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Request, java_ancestry
from jstring.review import review
from jstring.review_queue import select
from jstring.review_context import context_json
from tests.panel_packages import cases
from tests.test_review_contract import record

FACT,QUEUE = "class_hierarchy","class-hierarchy"
K = "class Page extends Base { private int red, blue; }"
P = "Page.java"
OPT = dict(model="privateFields",base="Base")


def request(sources,path=P,selected=K,options=OPT):
    a = sources[path].encode().index(selected.encode())
    return Request(path,a,a+len(selected.encode()),FACT,options)


def read(sources,path=P,selected=K,options=OPT):
    return Inspector(sources).decide(request(sources,path,selected,options)).answer["facts"][FACT]


def batch(sources):
    return {k:v.encode() for k,v in sources.items()}


class Names(TestCase):
    def test_independent_package_cases_and_queues(self):
        for name,sources,path,selected,contract,expected in cases():
            with self.subTest(name=name):
                self.assertEqual(read(sources,path,selected,contract)["comparison"],expected)
                r = review(None,batch(sources),[record(path,sources[path],selected)],
                           facts=FACT,contract=contract,whole_match=True)
                self.assertEqual(bool(select(r,QUEUE)[0]),expected!="absent")
                self.assertTrue(context_json(r))

    def test_visible_own_names_only(self):
        src = K.replace("private","protected")+" class Base { public int other; }"
        f = read({P:src},selected=K.replace("private","protected"))
        self.assertEqual(f["exposed"],[0,1])
        self.assertEqual([t["access"] for t in f["fields"]],["protected","protected"])
        self.assertEqual(f["depth"],1)
        self.assertNotIn("fields",read({P:K+" class Base {}"},options=dict(model="ancestry",base="Base")))

    def test_explicit_single_import_and_package_name_conflict(self):
        selected = "public class Sketch extends PanelBase {}"
        files = {"p/PanelBase.java":"package p; class PanelBase {}",
                 "q/PanelBase.java":"package q; public class PanelBase {}",
                 P:"package p; import q.PanelBase; "+selected}
        opts = dict(model="ancestry",base="q.PanelBase")
        self.assertEqual(read(files,selected=selected,options=opts)["comparison"],"absent")
        files[P] += " class PanelBase {}"
        self.assertFalse(read(files,selected=selected,options=opts)["complete"])

    def test_unchanged_child_source_cannot_reuse_parent_index(self):
        text = "class Page extends Swatch {}"
        before = {P:text,"Base.java":"class Base {}","Swatch.java":"class Swatch extends Base {}"}
        edited = {**before,"Swatch.java":"class Swatch {}"}
        opt = dict(model="ancestry",base="Base")
        rows = [record(P,text,text)]
        report = review(batch(before),batch(edited),rows,before_records=rows,
                        facts=FACT,contract=opt,whole_match=True)
        item, = report["items"]
        self.assertEqual([item[side]["facts"][FACT]["comparison"] for side in ("before","after")],
                         ["absent","present"])
        self.assertTrue(select(report,QUEUE)[0])

    def test_one_header_table_per_snapshot_no_mutable_observation_sharing(self):
        sources = {P:K,"Base.java":"class Base {}"}
        sources.update({f"Extra{i}.java":"class Extra"+str(i)+" { void f() {} }" for i in range(100)})
        view = Inspector(sources)
        req = request(sources)
        with patch.object(java_ancestry,"Headers",wraps=java_ancestry.Headers) as make:
            first,second = view.decide_many([req,req])
            first.answer["facts"][FACT]["chain"].clear()
            self.assertEqual(len(second.answer["facts"][FACT]["chain"]),2)
            self.assertEqual(view.decide(req).answer,second.answer)
            self.assertEqual(make.call_count,1)

    def test_inconsistent_absence_is_retained(self):
        sources = {P:K,"Base.java":"class Base {}"}
        report = review(None,batch(sources),[record(P,K,K)],whole_match=True,facts=FACT,contract=OPT)
        self.assertFalse(select(report,QUEUE)[0])
        for key,value in (("depth",True),("exposed",[0]),("fields",[]),("chain",[]),
                          ("baseTag","b"*64),("evidenceTag","x"*64),("derived",False)):
            broken = deepcopy(report)
            broken["items"][0]["after"]["facts"][FACT][key] = value
            self.assertTrue(select(broken,QUEUE)[0])

    def test_fail_closed_on_unsupported_or_over_budget_shapes(self):
        for decl in ("final class Base {}","class Base<T> {}","interface Base {}",r"class B\u0061se {}"):
            self.assertFalse(read({P:K,"Base.java":decl})["complete"])
        chain = "".join(f"class C{i} extends C{i+1} {{}}" for i in range(65))
        answer = read({P:K+" class Base extends C0 {} "+chain+"class C65 {}"})
        self.assertEqual(answer["status"],"exhausted")
        self.assertNotIn("chain",answer)
        for base in ("","a..B","a/B","a.B<T>","A"*129,True):
            sources = {P:K}
            r = Inspector(sources).decide(request(sources,options=dict(OPT,base=base)))
            self.assertEqual(r.to_dict()["reason"],"invalid_input")
