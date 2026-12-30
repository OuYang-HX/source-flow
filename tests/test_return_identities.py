"""Identity correlations for inert classroom objects."""
import unittest
from unittest.mock import patch

from jstring import Inspector, Request

OPTIONS = {"returns": "parameters"}


def ask(sources, file, marker=b"return z", options=OPTIONS):
    pos = sources[file].encode().rindex(marker) + 7
    return Inspector(sources), Request(file, pos, pos + 1, "identities", options)


def fact(decision):
    return decision.to_dict()["answer"]["facts"]["identities"]


def pairs(answer):
    names = {r["id"]: r["name"] for r in answer["variables"]}
    return {tuple(sorted((names[row["left"]], names[row["right"]]))): row["relation"]
            for row in answer["pairs"]}


def sample(file, call="pick(a,b)"):
    if file.endswith(".py"):
        return ("def pick(one, two): return two\n"
                "def draw(flag):\n    x=[]\n    y=[]\n    if flag:\n        a=x\n        b=y\n"
                "    else:\n        a=y\n        b=x\n    z=" + call + "\n    return z\n")
    if file.endswith(".java"):
        return ("class Paper { private static Object pick(Object one,Object two) {return two;}"
                " Object draw(boolean flag){Object x=new Object(),y=new Object(),a,b;"
                " if(flag){a=x;b=y;}else{a=y;b=x;}Object z=" + call + ";return z;}}")
    arg = "" if file.endswith(".js") else ": object"
    return ("function pick(one" + arg + ", two" + arg + "){return two;}"
            "function draw(flag" + ("" if not arg else ": boolean") + "){"
            "let x={}, y={}, a, b; if(flag){a=x;b=y;}else{a=y;b=x;}let z=" + call + ";return z;}")


class ParameterIdentityTests(unittest.TestCase):
    def test_correlations_and_detached_answers(self):
        for f in ["Paper.java", "a.py", "a.js", "a.ts", "a.tsx", "a.ets"]:
            with self.subTest(file=f):
                source = sample(f)
                view, req = ask({f: source}, f)
                base = Request(req.file, req.start, req.end, req.fact)
                a, b, c, d = map(fact, view.decide_many([base, req, req, base]))
                self.assertEqual(a, d)
                self.assertEqual(b, c)
                self.assertNotIn("returnLinks", a)
                self.assertEqual(pairs(a)["a", "z"], "unknown")
                self.assertEqual(pairs(b)["a", "z"], "distinct", b)
                self.assertEqual(pairs(b)["b", "z"], "must")
                self.assertEqual(pairs(b)["x", "z"], "may")
                link, = b["returnLinks"]
                for key, expected in (("argumentByteOffset", b"b"), ("parameterByteOffset", b"two")):
                    span = link[key]
                    self.assertEqual(source.encode()[span["start"]:span["end"]], expected)
                self.assertEqual(link["parameterIndex"], 1)
                self.assertEqual(b["boundaries"], [])
                b["returnLinks"].clear()
                self.assertEqual(fact(view.decide(req)), c)

    def test_projection_depends_on_each_actual_and_frame(self):
        src = sample("a.py").replace("z=pick(a,b)", "d=pick(a,b)\n    z=pick(d,a)")
        view, req = ask({"a.py": src}, "a.py")
        answer = fact(view.decide(req))
        self.assertEqual(pairs(answer)["a", "z"], "must")
        self.assertEqual(pairs(answer)["d", "z"], "distinct")
        self.assertEqual(len(answer["returnLinks"]), 2)

    def test_missing_indirect_and_unsupported(self):
        raw = sample("a.py")
        for src in [raw.replace("return two", "return []"), raw.replace("def pick", "async def pick"),
                    raw.replace("return two", "two=one; return two"), raw.replace("pick(a,b)", "pick(a,[])"),
                    raw.replace("pick(a,b)", "pick(a,b+[])"), raw.replace("pick(a,b)", "unknown(a,b)"),
                    raw.replace("z=pick", "pick=other\n    z=pick"), raw.replace("def pick", "@stamp\ndef pick")]:
            with self.subTest(case=src[:60]):
                view, req = ask({"a.py": src}, "a.py")
                answer = fact(view.decide(req))
                if answer["complete"]:
                    self.assertEqual(pairs(answer)["b", "z"], "unknown", answer)
                    self.assertEqual(answer["returnLinks"], [])
                    self.assertTrue(answer["boundaries"])

    def test_cross_file_edges(self):
        cases = [
            ("a.py", "pickers.py", "def pick(one,two): return two\n",
             "from pickers import pick\n" + sample("a.py").split("\n", 1)[1]),
            ("a.js", "pickers.js", "export function pick(one,two){return two;}",
             'import {pick} from "./pickers.js"; function draw' + sample("a.js").split("function draw", 1)[1]),
            ("Paper.java", "Pickers.java",
             "public class Pickers {public static Object pick(Object one,Object two){return two;}}",
             "class Paper { Object draw" + sample("Paper.java", "Pickers.pick(a,b)").split("Object draw", 1)[1])
        ]
        for file, provider, helper, text in cases:
            with self.subTest(file=file):
                for label, changed in [("distinct", helper), ("must", helper.replace("return two", "return one"))]:
                    view, req = ask({file: text, provider: changed}, file)
                    answer = fact(view.decide(req))
                    link, = answer["returnLinks"]
                    self.assertEqual(link["calleeFile"], provider)
                    self.assertEqual(link["callerFile"], file)
                    self.assertEqual(pairs(answer)["a", "z"], label)
                    i = link["parameterIndex"]
                    span = link["parameterByteOffset"]
                    self.assertEqual(changed.encode()[span["start"]:span["end"]], [b"one", b"two"][i])

    def test_ordinary_declaration_rebinding(self):
        for file, change in [("a.py", "pick=other\n"), ("a.js", "pick=other;"),
                             ("a.py", "def other():\n    global pick\n    pick=other\n"),
                             ("a.js", "function other(){pick=other;}")]:
            view, req = ask({file: sample(file) + "\n" + change}, file)
            answer = fact(view.decide(req))
            self.assertEqual(pairs(answer)["a", "z"], "unknown")
            self.assertEqual(answer["returnLinks"], [])
            self.assertTrue(answer["boundaries"])

    def test_budget_is_not_a_partial_answer(self):
        for limit in ("_MAX_CALLS", "_MAX_NODES"):
            view, req = ask({"a.py": sample("a.py")}, "a.py")
            with patch("jstring.return_identities." + limit, 0):
                answer = fact(view.decide(req))
            self.assertFalse(answer["complete"])
            self.assertFalse(answer.get("returnLinks"))
            self.assertEqual(answer["pairs"], [])
            self.assertIn("limit", answer["reasons"][0])

    def test_invalid_options_and_programmer_errors(self):
        for opt in ({}, {"returns": 1}, {"returns": "always"}, dict(OPTIONS, unbounded=True)):
            view, query = ask({"p.js": sample("p.js")}, "p.js", options=opt)
            self.assertEqual(view.decide(query).reason.value, "invalid_input")
        view, req = ask({"a.py": sample("a.py")}, "a.py")
        with patch("jstring.return_identities.project", side_effect=ValueError("injected")):
            with self.assertRaisesRegex(ValueError, "injected"):
                view.decide(req)
