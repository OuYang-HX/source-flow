"""Reached structural checks share object identities in a row and isolate rows."""
from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from tests.test_review_contract import record

FACT,QUEUE = "value_schema","value-schema"
SCHEMA = {"required":["x"],"properties":{"x":{"type":"string","minLength":1}}}
CROSS = {
    "Page.py": {
        "Page.py":'from tone import coat\ndef page(flag):\n    m={"x":""}\n    coat(m,flag)\n    draw(m)',
        "tone.py":'def coat(m,flag):\n    if flag:\n        m["x"]="blue"\n'},
    "Page.js": {
        "Page.js":'import {coat} from "./tone.js"; function page(flag){const m={x:""};coat(m,flag);draw(m);}',
        "tone.js":'export function coat(m,flag){if(flag){m.x="blue";}}'},
    "Page.java": {
        "Page.java":'class Page { static void page(boolean flag){ var m = new java.util.HashMap<String,Object>();'
                    ' m.put("x",""); Coat.fill(m,flag); draw(m); }}',
        "Coat.java":'class Coat { static void fill(java.util.Map<String,Object> m, boolean flag){'
                    ' if(flag){m.put("x","blue");} }}'},
    "Page.go": {
        "Page.go":'package paint\nfunc page(flag bool){\nm := map[string]any{"x":""}\ncoat(m,flag)\ndraw(m)\n}',
        "tone.go":'package paint\nfunc coat(m map[string]any,flag bool){if flag {m["x"]="blue"}}'},
}


def query(src,file="Page.js",flags=(0,),schema=SCHEMA):
    sources = src if type(src) is dict else {file:src}
    opts = dict(index=0,schema=schema,flow=dict(helpers="direct",booleanInputs=list(flags)))
    if file.endswith((".java",".go")):
        opts["layout"] = "java-collections" if file.endswith(".java") else "go-composite"
    row = record(file,sources[file],"draw(m)")
    report = review(None,{k:v.encode() for k,v in sources.items()},[row],whole_match=True,facts=FACT,contract=opts)
    return report,report["items"][0]["after"]["facts"][FACT]


class PathTests(TestCase):
    def test_four_cross_file_helpers(self):
        for file,sources in CROSS.items():
            with self.subTest(file=file):
                report,f = query(sources,file)
                self.assertEqual(f.get("matching"),[0],f.get("reasons"))
                self.assertEqual(f["reached"],[0,1])
                self.assertNotEqual(f["helpers"][0]["target"]["file"],file)
                self.assertTrue(select(report,QUEUE)[0])
                self.assertTrue(context_json(report,queue=QUEUE))

    def test_row_correlation_across_return_alias_and_mutation(self):
        src = ('function choose(a,b,p){return p?a:b;} function set(m,p){if(p){m.x="gold";}}'
               'function page(p){const a={x:"red"}; const b={x:""};const m=choose(a,b,p);'
               'set(m,!p);draw(m);}')
        report,f = query(src)
        self.assertEqual(f["matching"],[])
        self.assertEqual(len(f["helpers"]),2)
        self.assertFalse(select(report,QUEUE)[0])
        self.assertEqual(query(src.replace("set(m,!p)","set(m,p)"))[1]["matching"],[0])

    def test_reachability_and_no_proof_by_vacuity(self):
        code = 'function page(p,q){ const m={x:"rose"};if(!p||q){return;} draw(m); }'
        report,f = query(code,flags=(0,1))
        self.assertEqual(f["reached"],[2])
        self.assertFalse(select(report,QUEUE)[0])
        never,unknown = query(code.replace("!p||q","p||!p"),flags=(0,1))
        self.assertEqual(unknown["comparison"],"unknown")
        self.assertTrue(select(never,QUEUE)[0])

    def test_closed_branch_and_unknown_on_reached_branch(self):
        code = 'function page(p){const m={x:"ok"}; if(p){return;} if(p){alter(m);} draw(m);}'
        self.assertFalse(select(query(code)[0],QUEUE)[0])
        report,f = query(code.replace("if(p){alter","if(!p){alter"))
        self.assertEqual(f["comparison"],"unknown")
        self.assertTrue(select(report,QUEUE)[0])

    def test_multiple_variants_and_anonymous_literals(self):
        code = 'function page(p){const m=p?{x:"jade"}:{x:"ochre"};draw(m);}'
        report,f = query(code,schema={"properties":{"x":{"enum":["jade","ochre"]}}})
        self.assertEqual(len(f["variants"]),2)
        self.assertNotIn("jade",str(report))
        self.assertFalse(select(report,QUEUE)[0])

    def test_zero_input_helper_and_parameter_rebinding(self):
        code = ('def coat(m):\n    m={"x":""}\n    m["x"]="pale"\n'
                'def page():\n    m={"x":""}\n    coat(m)\n    draw(m)')
        self.assertEqual(query(code,"Page.py",())[1]["matching"],[0])

    def test_missing_external_helper_and_recursion_abstain(self):
        for code in ('function loop(m){loop(m);}', '', 'function loop(m){while(true){}}'):
            report,f = query(code+'function page(p){const m={x:"red"};loop(m);draw(m);}')
            self.assertEqual(f["comparison"],"unknown")
            self.assertTrue(select(report,QUEUE)[0])

    def test_budget_and_formal_limits(self):
        code = 'function page(p){const m={x:"red"};draw(m);}'
        self.assertTrue(select(query(code,flags=(1,))[0],QUEUE)[0])
        pos = code.index("draw(")
        for flags in ([0,0],[1,0],[True],[0,1,2,3,4]):
            contract = dict(index=0,schema=True,flow=dict(helpers="direct",booleanInputs=flags))
            req = Request("Page.js",pos,pos+7,FACT,contract)
            self.assertEqual(Inspector({"Page.js":code}).decide(req).reason.value,"invalid_input")

    def test_stale_flow_proofs_are_retained(self):
        code = 'function put(m){m.x="violet";} function page(p){const m={};put(m);draw(m);}'
        report,f = query(code)
        self.assertFalse(select(report,QUEUE)[0])
        for change in (dict(variants=[]),dict(input=True,inputs=True),dict(routes=[[0,[],0]]),
                       dict(reached=[False,True]),dict(matching=[1]),dict(flow={}),dict(helpers=[{}]),
                       dict(evidenceTag="z"*64),dict(sourceSteps=0)):
            changed = deepcopy(report)
            changed["items"][0]["after"]["facts"][FACT].update(change)
            self.assertTrue(select(changed,QUEUE)[0])
