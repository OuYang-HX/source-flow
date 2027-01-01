"""Backward text origin, distinct from either constant evaluation or trust."""
import json
from unittest import TestCase

from jstring import Inspector, Reason, Request
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from tests.test_review_contract import record


FACT = "argument_sources"
LOCAL = dict(boundary="function", selection="argument", returns="text", agreement="expressions")
UPSTREAM = dict(LOCAL, boundary="snapshot", resolution="direct-names", callerIndex="by-name")
NAME = "Board.py"


def decision(src, target, opts=LOCAL, file=NAME):
    start = src.encode().rindex(target.encode())
    return Inspector({file:src}).decide(Request(file, start, start+len(target.encode()), FACT, opts))


def source(helper, argument):
    return helper + "\ndef paint(word):\n    draw(" + argument + ")\n"


def report(src, target):
    return review(None, {NAME:src.encode()}, [record(NAME, src, target, start=src.rindex(target))],
                  captures="X", facts=FACT, contract=dict(UPSTREAM))


class TextComponents(TestCase):
    def test_nested_calls_and_caller_identity(self):
        item = 'wrap(wrap(word + "rose"))'
        src = source('def wrap(x: str) -> str:\n    border = "fringe" + x\n    return border', item)
        one = decision(src, item).answer["facts"][FACT]
        self.assertEqual(one["comparison"], "parameter-component")
        self.assertFalse(one["indexUsed"])
        src += 'def north(): paint("tile")\ndef west(): paint("tile")\n'
        result = report(src, item)
        after = result["items"][0]["after"]["facts"][FACT]
        self.assertEqual(after["comparison"],"literal-only")
        self.assertEqual(after["agreement"]["comparison"],"uniform")
        self.assertEqual(after["invocations"],2)
        self.assertEqual(len([n for n in after["nodes"] if n["kind"]=="call-return"]),2)
        self.assertFalse(select(result,"argument-agreement")[0])
        changed = report(src.replace('west(): paint("tile")','west(): paint("wood")'),item)
        self.assertEqual(len(select(changed,"argument-agreement")[0]),1)
        page = context_json(changed,queue="argument-agreement").decode()
        for view in (page, json.dumps(result)):
            for token in ("fringe","rose","tile","wood"):
                self.assertNotIn(token, view)
        self.assertIn('"returns":"text"', page.replace(" ",""))

    def test_prefix_and_discarded_arguments_must_be_checked(self):
        helper = 'def pair(x,y): return x'
        for item in ('pair("rim",unknown())', 'pair("rim", "m"+unknown())',
                     'pair("rim", missing)', 'pair(unknown(), "edge")', 'pair("x", 8)'):
            with self.subTest(item=item):
                self.assertEqual(decision(source(helper, item),item).reason, Reason.UNSUPPORTED)
        item = 'pair("rim",word + "lilac")'
        known = decision(source(helper,item),item)
        self.assertEqual(known.answer["facts"][FACT]["comparison"],"literal-only")
        for body in ('saved = "ink"','saved = unmodeled()', 'x = "rose"', 'saved = saved'):
            definition = 'def pair(x,y):\n    ' + body + '\n    return x'
            self.assertEqual(decision(source(definition,item),item).reason, Reason.UNSUPPORTED)

    def test_model_boundaries(self):
        item = 'fold("light")'
        for fn in ('async def fold(x): return x','def fold(x: int): return x',
                   'def fold(x) -> int: return 9','def fold(x): return x.lower()',
                   'def fold(x): return x if x else "tile"', 'def fold(x): return fold(x)'):
            with self.subTest(fn=fn):
                self.assertEqual(decision(source(fn,item),item).reason,Reason.UNSUPPORTED)
        src = source('def fold(x): return x',item)
        self.assertEqual(decision(src,item,dict(LOCAL,returns="locals")).reason,Reason.UNSUPPORTED)
        for opts in (dict(LOCAL,operators="eager"),dict(UPSTREAM,effects="scalar-aliases"),
                     {"boundary":"function","returns":"text"},dict(LOCAL,returns=["text"])):
            self.assertEqual(decision(src,item,opts).reason,Reason.INVALID_INPUT)
        self.assertEqual(decision('fn f() { draw("ink"); }','"ink"',file="Art.rs").reason,Reason.UNSUPPORTED)

    def test_java_plain_static_and_shadowed_formal(self):
        src = """class Board {
            static String frame(String mark) {
                final String text = "mat" + mark;
                return text;
            }
            static void paint(String word) { draw(frame(word)); }
            static void install() { paint("leaf"); }
        }"""
        item = "frame(word)"
        q = decision(src,item,UPSTREAM,"Board.java")
        self.assertEqual(q.answer["facts"][FACT]["agreement"]["comparison"],"uniform")
        for altered in (src.replace("static String","String"),
                        src.replace('final String text','final String mark'),
                        src.replace('String frame','Object frame')):
            self.assertEqual(decision(altered,item,UPSTREAM,"Board.java").reason,Reason.UNSUPPORTED)

    def test_depth_and_local_limits(self):
        step = 'wrap("chalk")'
        body = '\n'.join('    tone%d = "red"' % i for i in range(9))
        heavy = 'def wrap(word):\n' + body + '\n    return word'
        self.assertEqual(decision(source(heavy,step),step).reason,Reason.EXHAUSTED)
        long = 'wrap(' * 18 + '"ink"' + ')' * 18
        self.assertEqual(decision(source('def wrap(t): return t',long),long).reason,Reason.EXHAUSTED)
