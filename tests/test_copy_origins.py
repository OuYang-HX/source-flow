"""Explicit contracts over simple copy paths, independent of the study corpus."""
import re
import unittest

from jstring import Inspector, Request


def point(start, width=1):
    return dict(start=start, end=start + width)


def answer(src, ext, args, slots="ab", *, stale=False, bare=False):
    raw = src.encode()
    fn = raw.index(b"dot")
    expr = ("dot(" + args + ")").encode()
    start = raw.rindex(expr)
    formal = raw.index(b"(", fn) + 1
    here = raw.index(b"(", raw.index(b"ink")) + 1
    def declaration(key, offset):
        return point(offset + re.search(rb"\b" + key.encode() + rb"\b", raw[offset:]).start())

    pairs = [dict(parameter=declaration(name, formal), source=declaration(slot, here))
             for name, slot in zip("uv", slots, strict=True)]
    mode = dict(target=point(start if stale else fn, 3), pairs=pairs[::-1])
    file = "paper." + ext
    view = Inspector({file: raw})
    args = (file, start, start + len(expr), "argument_origins")
    req = Request(*args) if bare else Request(*args, mode)
    return view.decide(req).to_dict()


def py(body, args):
    return "def dot(u,v):\n    pass\n\ndef ink(a,b):\n" + body + f"    dot({args})\n"


class CopyOrigins(unittest.TestCase):
    def test_permutations_and_copies(self):
        for ext, code in (("py", py("    k = a\n    m = k\n", "b,m")),
                          ("cpp", "void dot(int u,int v){} void ink(int a,int b){int k=a; int m=k; dot(b,m);}"),
                          ("js", "function dot(u,v){} function ink(a,b){let k=a; const m=k; dot(b,m);}"),
                          ("ts", "function dot(u:number,v:number){} function ink(a:number,b:number)"
                                 "{let k:number=a; const m=k; dot(b,m);}")):
            with self.subTest(lang=ext):
                reply = answer(code, ext, "b,m")
                self.assertEqual(reply["reason"], "solved", reply)
                fact = reply["answer"]["facts"]["argument_origins"]
                self.assertEqual(fact["verdict"], "permuted")
                self.assertEqual([row["role"] for row in fact["arguments"][1]["path"]],
                                 ["read", "write", "read", "write", "read", "parameter"])
                reply = answer(code, ext, "b,m", bare=True)
                self.assertNotIn("verdict", reply["answer"]["facts"]["argument_origins"])

    def test_multiple_references_and_fixed_sources(self):
        for expected, args, order in (("matched", "b,b", "bb"), ("duplicate", "b,b", "ab"),
                                      ("different", "a,2", "ab")):
            reply = answer(py("", args), "py", args, order)
            self.assertEqual(reply["reason"], "solved", reply)
            self.assertEqual(reply["answer"]["facts"]["argument_origins"]["verdict"], expected)

    def test_unsupported_cases_keep_unknown_roles(self):
        for body, args, stale in (("    t = b\n    t = a\n", "t,a", False),
                                  ("    t = missing\n", "a,b", False),
                                  ("", "a+1,b", False), ("", "a,b", True),
                                  ("    dot = a\n", "a,b", False)):
            reply = answer(py(body, args), "py", args, stale=stale)
            self.assertNotEqual(reply["reason"], "solved", reply)
            if reply.get("answer"):
                self.assertEqual(reply["answer"]["facts"]["argument_origins"]["verdict"], "unknown")

    def test_typed_script_grammars_use_their_own_scope(self):
        text = ("function dot(u:number,v:number):void{}\n"
                "function ink(a:number,b:number):void{let w:number=b; dot(w,a);}")
        for ext in ("tsx", "ets"):
            reply = answer(text, ext, "w,a")
            self.assertEqual(reply["reason"], "solved", reply)
            self.assertEqual(reply["answer"]["facts"]["argument_origins"]["verdict"], "permuted")
            # Resolving the declaration here does not enable a new default
            # written-count query for these dialects.
            raw = text.encode()
            start = raw.index(b"dot(w,a)")
            view = Inspector({"art." + ext: raw})
            legacy = view.decide(Request("art." + ext, start, start + 8, "arity")).to_dict()
            self.assertFalse(legacy["answer"]["facts"]["arity"]["complete"])
