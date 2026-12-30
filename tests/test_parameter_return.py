"""Parse inert functions through the same resolver used by callers."""
import unittest

from jstring import Evaluator
from jstring.direct_calls import DirectCalls, Unresolved
from jstring.parameter_return import project


def projection(ext, definition, call="pick(a,b)"):
    file = "Pair." + ext
    if ext == "java":
        source = "class Pair {" + definition + " Object use(Object a,Object b){return " + call + ";}}"
    elif ext == "py":
        source = definition + "\ndef use(a,b): return " + call
    else:
        source = definition + "\nfunction use(a,b){return " + call + ";}"
    ev = Evaluator({file: source})
    start = source.encode().rindex(call.encode())
    node = ev.exact_node(file, start, start + len(call.encode()))
    return project(DirectCalls(ev).resolve(file, node), ev.language_of(file))


class ParameterReturn(unittest.TestCase):
    def test_positions(self):
        for ext, definition, expected in [
            ("java", "public static Object pick(final Object x,Object y){return y;}", 1),
            ("py", "def pick(x: int,y): return x", 0),
            ("js", "function pick(x,y){return /* item */ y}", 1),
            *((ext, "export function pick(x:number,y:number):number{return y;}", 1)
              for ext in ("ts", "tsx", "ets")),
        ]:
            with self.subTest(ext=ext):
                self.assertEqual(projection(ext, definition), expected)

    def test_reject(self):
        for ext, definition in [
            ("java", "Object pick(Object x,Object y){return x;}"),
            ("java", "static Object pick(int x,Object y){return y;}"),
            ("java", "static int pick(Integer x,Object y){return x;}"),
            ("java", "static Object pick(Object x,Object... y){return x;}"),
            ("py", "def pick(x,y): return (x)"),
            ("py", "def pick(x,y): x=y; return x"),
            ("py", "@wrap\ndef pick(x,y): return x"),
            ("py", "async def pick(x,y): return x"),
            ("js", "function pick(x,y){return\ny;}"),
            ("js", "function pick(x,y){return /*\n*/ y;}"),
            ("js", "function pick(x,y){return z;}"),
            ("js", "function pick(x,y){return x+y;}"),
            ("js", "function* pick(x,y){return x;}"),
            ("js", "const pick=(x,y)=>{return x;};"),
            ("ts", "function pick(x,y=1){return x;}"),
            ("js", "function pick(x,y){/*" + "a"*33000 + "*/return x;}"),
        ]:
            with self.subTest(ext=ext, definition=definition[:48]), self.assertRaises(Unresolved):
                projection(ext, definition)

    def test_all_actuals_must_be_identifiers(self):
        for call in ("pick(a,b.x)", "pick(a,1)", "pick(a,...b)"):
            with self.subTest(call=call), self.assertRaises(Unresolved):
                projection("js", "function pick(x,y){return x;}", call)
