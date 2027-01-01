from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from tests.test_review_contract import record

FACT = "argument_transfer"
QUEUE = "argument-transfer"
RULE = dict(entry="paint",inputMask=1,outputMask=2,where=[dict(argument=0,op="eq",value="paper")])
SOURCE = ('def place(k, v): draw(k, v)\n'
          'def paint(x, y):\n    place("paper", y)\n    place("box", x)\n')


def report(src=SOURCE,call="draw(k, v)",options=RULE):
    return review(None,{"Page.py":src.encode()},[record("Page.py",src,call)],
                  whole_match=True,facts=FACT,contract=options)


def result(page):
    return page["items"][0]["after"]["facts"][FACT]


class RoutedText(TestCase):
    def test_do_not_pool_different_call_fields(self):
        page = report()
        f = result(page)
        self.assertEqual(f.get("origins"),[[0,2],[0,1]],f)
        self.assertEqual(f["admitted"],[True,False])
        self.assertEqual(f["transferred"],[False,False])
        self.assertFalse(select(page,QUEUE)[0])
        other = report(SOURCE.replace('"box"','"paper"'))
        self.assertEqual(result(other)["transferred"],[False,True])
        self.assertTrue(select(other,QUEUE)[0])
        raw = context_json(other,queue=QUEUE)
        self.assertIn(b'"transferred":1',raw)
        self.assertNotIn(b"paper",raw)

    def test_filters_and_guards_share_the_same_input(self):
        call = "draw(x, x)"
        src = 'def paint(x):\n    if x != "paper": draw(x, x)\n'
        r = report(src,call,dict(RULE,conditions="local"))
        self.assertEqual(result(r).get("admitted"),[False],result(r))
        self.assertFalse(select(r,QUEUE)[0])
        same = report(src.replace("!=","=="),call,dict(RULE,conditions="local"))
        # A copied word restricted to one spelling is still copied.
        self.assertEqual(result(same)["transferred"],[True])
        self.assertTrue(select(same,QUEUE)[0])

    def test_two_tests_on_one_word_and_membership_after_a_join(self):
        call = "draw(x, x, y)"
        src = "def paint(x, y): "+call+"\n"
        for op,value,expected in (("ends","per",True),("eq","ink",False),("contains","ag",False)):
            spec = dict(RULE,where=RULE["where"]+[dict(argument=0,op=op,value=value)])
            f = result(report(src,call,spec))
            self.assertEqual(f.get("transferred"),[expected],f)
        call = 'draw("p" + x, y + x)'
        src = 'def paint(x, y): '+call+'\n'
        self.assertEqual(result(report(src,call)).get("transferred"),[True])
        r = report(src,call,dict(RULE,letters="pa"))
        self.assertEqual(result(r).get("admitted"),[False],result(r))
        self.assertFalse(select(r,QUEUE)[0])

    def test_opaque_inputs_and_bounds_are_retained(self):
        for source,contract in ((SOURCE.replace('"box"',"missing()"),RULE),
                                (SOURCE.replace("paint(x, y)","paint(x: int, y)"),RULE),
                                (SOURCE,dict(RULE,outputMask=8)),(SOURCE,dict(RULE,inputMask=8)),
                                (SOURCE,dict(RULE,where=[dict(argument=4,op="ends",value="z")]))):
            page = report(source,options=contract)
            self.assertEqual(result(page)["comparison"],"unknown")
            self.assertTrue(select(page,QUEUE)[0])
        with patch("jstring.word_effects._LIMIT",0):
            self.assertEqual(result(report())["status"],"exhausted")

    def test_contract_validation_and_snapshot_copy(self):
        for change in (dict(where=[]),dict(entry=""),dict(inputMask=0),dict(hidden=True),
                       dict(where=[dict(argument=True,op="eq",value="a")]),dict(where=[None]),
                       dict(where=[dict(argument=1,op="eq",value="")]),dict(outputMask=False)):
            with self.assertRaises(ValueError):
                report(options=dict(RULE,**change))
        rule = deepcopy(RULE)
        def rows():
            rule["where"][0]["value"] = "box"
            yield record("Page.py",SOURCE,"draw(k, v)")
        page = review(None,{"Page.py":SOURCE.encode()},rows(),whole_match=True,facts=FACT,contract=rule)
        self.assertEqual(result(page)["admitted"],[True,False])

    def test_replay_checks_table_site_masks_and_invocations(self):
        good = report()
        for edit in (lambda f:f.update(outputMask=True),lambda f:f.update(origins=[[0,1],[0,2]]),
                     lambda f:f.update(admitted=[True,True]),lambda f:f["where"][0].update(argument=1),
                     lambda f:f["guards"].update(gate="11"),lambda f:f["guards"]["tests"][0].update(node=12345),
                     lambda f:f.update(inputMask=2),lambda f:f.update(invocations=3),
                     lambda f:f["proof"].update(literals=[]),lambda f:f.update(conditions="local"),
                     lambda f:f["transferred"].__setitem__(0,0)):
            item = deepcopy(good)
            edit(result(item))
            self.assertTrue(select(item,QUEUE)[0])

    def test_updates_to_separate_entry_file(self):
        body = "def place(k,v): draw(k,v)\n"
        other = 'from A import place\ndef paint(x,y): place("paper",y)\n'
        reader = Inspector({"A.py":body,"B.py":other})
        request = Request("A.py",body.index("draw"),len(body)-1,FACT,dict(RULE,entryFile="B.py"))
        def answer(view):
            return view.decide(request).answer["facts"][FACT]["comparison"]
        self.assertEqual(answer(reader),"absent")
        revised = reader.updated({"A.py":body,"B.py":other.replace('",y)','",x)')})
        self.assertEqual(answer(revised),"present")
        self.assertEqual(answer(reader),"absent")

    def test_straight_line_native_calls_require_immutable_definitions(self):
        source = ('void post(const char *a, const char *b) {}\n'
                  'void paint(const char *x, const char *y) { post("box", x); post("paper", y); }\n')
        def ask(src,call):
            a = src.rindex(call)
            q = Request("Art.cpp",a,a+len(call),FACT,RULE)
            return Inspector({"Art.cpp":src}).decide(q).answer["facts"][FACT]
        call = 'post("paper", y)'
        self.assertEqual(ask(source,call)["comparison"],"absent")
        for src in (source.replace("post(\"box", "absent(\"box"),
                    source.replace("const char *b","char *b"),
                    source.replace("; post", "; x = y; post"),
                    source.replace("; post", "; const char *z = y; post"),
                    source.replace("post(\"box\", x)", "post(\"box\")"),
                    source.replace("post(\"box\", x)", "post(\"box\", missing())")):
            self.assertEqual(ask(src,call)["comparison"],"unknown",src)
