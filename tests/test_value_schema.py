"""Conditional structural evidence from source data, local copies and spreads."""
from copy import deepcopy
import json
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from tests.test_review_contract import record

FACT,QUEUE = "value_schema","value-schema"
SCHEMA = {"type":"object","required":["shade"],"properties":{"shade":{"type":"string","minLength":1}}}


def ask(src,schema=SCHEMA,path="A.js",index=0):
    a = src.encode().rindex(b"draw(")
    b = src.encode().rindex(b")")+1
    return Inspector({path:src}).decide(Request(path,a,b,FACT,dict(index=index,schema=schema)))


def answer(*args,**kwargs):
    return ask(*args,**kwargs).answer["facts"][FACT]


def page(src,schema=SCHEMA):
    row = record("A.js",src,src[src.rindex("draw("):src.rindex(")")+1])
    return review(None,{"A.js":src.encode()},[row],whole_match=True,facts=FACT,contract=dict(index=0,schema=schema))


class Values(TestCase):
    def test_spread_copy_and_last_definition(self):
        cases = [("A."+ext,"const a = {shade: null}; const b = a; draw({...b, shade: 'blue'});")
                 for ext in ("js","ts","tsx","ets")]
        cases.append(("A.py","a = {'shade': None}\nb = a\ndraw({**b, 'shade': 'blue'})"))
        for path,src in cases:
            f = answer(src,path=path)
            self.assertTrue(f["valid"])
            self.assertEqual(f["shape"],["object",[["k0",5,["string",4]]]])
        self.assertEqual(answer("const a = {shade:''}; draw({shade:'blue', ...a})")["issue"],"minLength")

    def test_presence_differs_from_value(self):
        schema = {"properties":{"shade":{"type":"string","minLength":1}}}
        self.assertTrue(answer("draw({})",schema)["valid"])
        self.assertFalse(answer("draw({shade:null})",schema)["valid"])
        self.assertFalse(answer("draw({shade:''})",schema)["valid"])
        self.assertEqual(answer("draw({})")["issue"],"required")

    def test_array_copy_at_second_parameter(self):
        schema = {"type":"array","minItems":3,"items":{"type":"integer"}}
        for src,path in (("const a=[2,3]; draw(0,[1,...a,])","A.js"),
                         ("a=[2,3]\ndraw(0,[1,*a,])","A.py")):
            self.assertTrue(answer(src,schema,path,1)["valid"])
            self.assertFalse(answer(src,schema,path,0)["valid"])

    def test_own_unicode_fields_and_lengths(self):
        schema = {"required":["纸"],"properties":{"纸":{"minLength":1,"maxLength":1}}}
        src = 'draw({"纸":"🖼"})'
        f = answer(src,schema)
        self.assertTrue(f["valid"])
        self.assertEqual(f["argument"]["byteOffset"]["end"],len(src.encode())-1)
        self.assertFalse(select(page(src,schema),QUEUE)[0])

    def test_script_values_and_serialization(self):
        for src,kind in (("1.0","integer"),("-0","integer"),("1.2","number"),("true","boolean")):
            self.assertTrue(answer("draw("+src+")",{"type":kind})["valid"])
        self.assertFalse(answer("draw(true)",{"type":"number"})["valid"])
        self.assertTrue(answer("draw(1)",{"type":"number"})["valid"])

    def test_keep_side_effects_dynamic_fields_and_ambiguous_calls(self):
        for src in ("draw(new Box())", "const a={shade:'a'}; touch(a); draw(a)",
                    "const a={shade:'a'}; a.shade=null; draw(a)", "draw({['shade']:'x'})",
                    "draw({get shade(){return 'x'}})", "draw({__proto__:null})",
                    "draw(...xs)", "draw([1,,3])", "draw(2e1000)", "draw(9007199254740993)",
                    "draw(0.9999999999999999999999)", "draw({shade:'a'}, fill())"):
            with self.subTest(src=src):
                self.assertEqual(answer(src)["comparison"],"unknown")
                self.assertTrue(select(page(src),QUEUE)[0])
        for src in ("a = {}\na.update({})\ndraw(a)","a = {}\na['shade']='b'\ndraw(a)",
                    "draw([x for x in y])","draw(shade=42)"):
            self.assertEqual(answer(src,path="A.py")["comparison"],"unknown")

    def test_slice_ends_at_definition(self):
        src = "function paint(){ other(); const shade='c'; const a={shade}; return draw(a); }"
        self.assertTrue(answer(src)["valid"])
        self.assertTrue(answer("def paint():\n    other()\n    a={'shade':'c'}\n    return draw(a)",path="A.py")["valid"])

    def test_do_not_copy_property_names_or_values(self):
        src = 'draw({"indigoMark":"blueFeather","spareBrush":"greenPaper"})'
        report = page(src,{"required":["indigoMark"]})
        text = json.dumps(report)+str(context_json(report))
        for word in ("indigoMark","blueFeather","spareBrush","greenPaper"):
            self.assertNotIn(word,text)
        self.assertFalse(select(report,QUEUE)[0])

    def test_incomplete_or_inconsistent_evidence_stays_selected(self):
        report = page("draw({shade:'red'})")
        self.assertFalse(select(report,QUEUE)[0])
        for change in (dict(steps=True),dict(nodes=False),dict(index=1),dict(valid=1),dict(issue="type"),
                       dict(shape=["object",[["k0",5,["string",True]]]]),dict(shape=["null"]),
                       dict(lengths=[2]),dict(schema=True),dict(schema={"required":[False]}),
                       dict(argument={}),dict(schemaTag="a"*64),dict(evidenceTag="1"*64)):
            modified = deepcopy(report)
            modified["items"][0]["after"]["facts"][FACT].update(change)
            self.assertTrue(select(modified,QUEUE)[0])

    def test_invalid_contract_and_unsupported_assertions(self):
        for schema in (None,42,[],{"minItems":2.5},{"x":"x"*65537}):
            self.assertEqual(ask("draw([])",schema).reason.value,"invalid_input")
        cyclic = {}
        cyclic["if"] = cyclic
        self.assertEqual(ask("draw([])",cyclic).reason.value,"invalid_input")
        for schema in ({"$ref":"external"},{"required":["a","a"]},{"type":"missing"},
                       {"minItems":True},{"items":[]},{"anyOf":[True,{"unrecognized":1}]}):
            self.assertEqual(answer("draw([])",schema)["status"],"unsupported")
            self.assertTrue(select(page("draw([])",schema),QUEUE)[0])

    def test_shared_value_expansion_is_bounded(self):
        src = "const a0=[];\n"+"".join(f"const a{i+1}=[a{i},a{i}];\n" for i in range(11))+"draw(a11)"
        self.assertEqual(answer(src,True)["status"],"exhausted")
        self.assertTrue(select(page(src,True),QUEUE)[0])
