"""Exact integer changes in compact PR reports and the command-line adapter."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from jstring import review_cli
from jstring.git_snapshot import GitPair
from jstring.range_comparison import compare
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_plan import review_rules, context_json as plan_context
from jstring.review_queue import select
from tests.test_guarded_range import ARG, draw
from tests.test_integer_change import ranges, conditions
from tests.test_review_contract import record


def change(report,queue="range-change"):
    data = json.loads(context_json(report,queue=queue))
    row, = data["items"]
    return row["integerChange"]


class IntegerContext(TestCase):
    def test_moved_hole_and_constant_intersection(self):
        page = ranges("if (tone == 3) return; int ink = 4;","if (tone == 4) return; int ink = 4;")
        old = json.dumps(page)
        diff = change(page)
        self.assertEqual((diff["added"],diff["removed"],diff["different"],diff["same"]),(1,1,0,49))
        self.assertEqual(diff["first"],dict(input=3,change="added",before=None,after=4))
        self.assertEqual(json.dumps(page),old)
        diff = change(ranges("int ink = 0;", "int ink = tone + 20;"))
        self.assertEqual((diff["different"],diff["same"],diff["first"]["input"]),(50,1,-19))

    def test_conditions_and_explicit_queue_separation(self):
        page = conditions("int ink = x;","int ink = -x;")
        diff = change(page,"condition-change")
        self.assertEqual((diff["different"],diff["same"]),(20,1))
        self.assertEqual(diff["first"],dict(input=-10,change="value",before="true",after="false"))
        page = ranges("int ink = tone;","int ink = tone + 0;")
        self.assertFalse(select(page,"range-change")[0])
        self.assertTrue(select(page,"guarded-range")[0])
        with self.assertRaises(ValueError):
            select(page,"condition-change")

    def test_ordered_partition_comparison_against_finite_enumeration(self):
        groups = [[],[[-6,5,0,2]],[[0,0,4,1],[1,5,1,0]]]
        for m in (-3,-1,0,1,2):
            for n in (-2,0,3):
                groups.append([[-5,-1,m,n],[2,5,1-m,2+n]])
        def values(rows):
            return {x:m*x+n for a,b,m,n in rows for x in range(a,b+1)}
        for left in groups:
            for right in groups:
                a,b = values(left),values(right)
                common = a.keys() & b.keys()
                diff = compare(left,right,-6,5)
                self.assertEqual(diff["same"],sum(a[x]==b[x] for x in common))
                self.assertEqual(diff["different"],sum(a[x]!=b[x] for x in common))
                self.assertEqual(diff["added"],len(b.keys()-a.keys()))
                self.assertEqual(diff["removed"],len(a.keys()-b.keys()))
                first = next((x for x in range(-6,6) if a.get(x)!=b.get(x)),None)
                self.assertEqual((diff["first"] or {}).get("input"),first)

    def test_multiple_call_paths_have_no_implicit_order(self):
        term,path = "emit(t)","Palette.java"
        src = ("class Palette { static void view(int t){ emit(t); }"
               "static void warm(int x){ view(x); } static void cool(int y){ view(y); }}")
        new = src.replace("view(x)","view(x + 0)")
        policy = dict(ARG,callers="locals")
        page = review({path:src.encode()},{path:new.encode()},[record(path,new,term)],
                      before_records=[record(path,src,term)],whole_match=True,facts="guarded_range",contract=policy)
        self.assertTrue(select(page,"range-change")[0])
        self.assertNotIn("integerChange",json.loads(context_json(page,queue="range-change"))["items"][0])

    def test_review_plan_exposes_only_an_observed_change(self):
        path,term = "Panel.java","emit(ink)"
        a,b = [draw("int ink = "+v+"; "+term+";") for v in ("tone","tone + 1")]
        rule = dict(match=True,fact="guarded_range",contract=ARG,queue="range-change")
        result = review_rules({path:a.encode()},{path:b.encode()},[record(path,b,term)],
                              before_records=[record(path,a,term)],plan={"paint":rule})
        group, = json.loads(plan_context(result))["groups"]
        item, = group["context"]["items"]
        self.assertEqual(item["integerChange"]["different"],51)

    def test_cli_uses_the_interval_input_axis(self):
        cli = argparse.ArgumentParser()
        review_cli.add_review(cli.add_subparsers())
        path,term = "Panel.java","emit(ink)"
        a,b = [draw("int ink = "+v+"; "+term+";") for v in ("tone","5 - tone")]
        pair = GitPair("1"*40,"2"*40,{path:a.encode()},{path:b.encode()})
        with TemporaryDirectory() as tmp:
            inputs = [Path(tmp)/s for s in ("before","after")]
            for dest,src in zip(inputs,(a,b),strict=True):
                dest.write_text(json.dumps(record(path,src,term)),encoding="utf-8")
            args = cli.parse_args(["review","--base","1"*40,"--before",str(inputs[0]),"--after",str(inputs[1]),
                    "--match","--format","context-pages","--queue","range-change","--facts","guarded_range",
                    "--contract",json.dumps(ARG),"--",path])
            with patch("jstring.git_snapshot.read_pair",return_value=pair),patch("jstring.review_cli._write_output") as emit:
                args.run(args)
            item, = json.loads(emit.call_args.args[0])["items"]
            self.assertEqual(item["integerChange"]["different"],51)

    def test_single_caller_has_explicit_arrival_witness(self):
        from examples import shade_capture
        from tests.test_range_capture import row
        res = shade_capture.compare([row(shade_capture.BEFORE)],[row(shade_capture.AFTER)])
        diff = change(res["groups"][0]["report"])
        self.assertEqual((diff["added"],diff["same"],diff["alignment"]),(1,8,"single-route"))
        self.assertEqual(diff["first"],dict(input=7,change="added",before=None,after=8))

    def test_sql_false_to_unknown_affects_truth_but_not_admission(self):
        from tests.test_guarded_range import WHERE
        path = "paint.sql"
        a,b = "WHERE tone < 0","WHERE tone < 0 OR tone > NULL"
        prefix = "SELECT tone FROM panel "
        def sql(fact,contract):
            return review({path:(prefix+a).encode()},{path:(prefix+b).encode()},
                          [record(path,prefix+b,b)],before_records=[record(path,prefix+a,a)],
                          whole_match=True,facts=fact,contract=contract,pair_by_context=True)
        self.assertFalse(select(sql("guarded_range",WHERE),"range-change")[0])
        opt = dict(property="always-false",column="tone",minParameter=-20,maxParameter=30)
        diff = change(sql("condition_state",opt),"condition-change")
        self.assertEqual((diff["different"],diff["same"],diff["alignment"]),(31,20,"column"))
        self.assertEqual(diff["first"],dict(input=0,change="value",before="false",after="unknown"))
