"""A local-flow budget differs from a count of all validated caller signatures."""
from unittest import TestCase

from jstring import Inspector
from tests.test_argument_sources import TWO, kinds, query, raw_at


class Endpoints(TestCase):
    def test_only_transparent_parentheses_keep_a_literal_endpoint(self):
        src = ("# 画作\ndef mark(caption): return caption\n"
               "def tile(): return mark((((42))))")
        a = query(src, max_functions=1, literal_endpoints=True)
        self.assertEqual(a, query(src))
        route, = a["paths"]
        self.assertEqual(raw_at({"a.py":src}, route["steps"][0]["argument"]), b"(((42)))")
        self.assertEqual(raw_at({"a.py":src}, route["terminal"]["site"]), b"42")
        for replacement in ("x", "2+4", "3 if p else 4", "mark(9)", "1,"):
            row = query(src.replace("42",replacement), max_functions=1, literal_endpoints=True)
            self.assertTrue(row["truncated"],row)
            self.assertNotIn("literal",kinds(row))
        # Grouping must not be traversed outside the work limit.
        for work in (30, 45, 60, 70, 100, 120):
            self.assertEqual(query(src,max_work=work),query(src,max_work=work,literal_endpoints=True))

    def test_reentrant_parent_is_still_a_dependency(self):
        text = ("def mark(caption): return mark((caption))\n"
                "def tile(): return mark((1))")
        a = query(text, max_functions=1, literal_endpoints=True)
        self.assertEqual(a, query(text))
        self.assertCountEqual(kinds(a), ["cycle","literal"])
        self.assertFalse(a["complete"])

    def test_policy_does_not_silently_relax_explicit_limits(self):
        plain = query(TWO,max_functions=2)
        self.assertEqual(kinds(plain),["literal"])
        self.assertTrue(plain["truncated"])
        both = query(TWO,max_functions=1,literal_endpoints=True)
        self.assertTrue(both["complete"])
        self.assertEqual(kinds(both),["literal","literal"])
        for k,cap in (("max_functions",0),("max_sites",4),("max_paths",1),
                      ("max_work",1),("max_depth",0)):
            report = query(TWO,literal_endpoints=True,**{k:cap})
            self.assertTrue(report["truncated"])
            self.assertFalse(report["complete"])
        for word in (0,1,"true",None):
            with self.assertRaises(ValueError):
                query(TWO,literal_endpoints=word)
            with self.assertRaises(ValueError):
                Inspector({"a.py":TWO},literal_endpoints=word)

    def test_one_owner_can_later_need_local_analysis(self):
        text = ("def mark(caption):return caption\n"
                "def tile():\n a=mark(4)\n p=7\n return mark(p)")
        prefix = query(text,literal_endpoints=True,max_functions=1)
        self.assertTrue(prefix["truncated"])
        self.assertEqual(kinds(prefix),["literal"])
        report = query(text,literal_endpoints=True,max_functions=2)
        self.assertEqual(report,query(text))
        self.assertTrue(report["complete"])
        self.assertEqual(kinds(report),["literal","literal"])

    def test_closed_scope_and_native_guards_are_still_checked(self):
        for text,file in (
                ("def mark(caption):return caption\ndef tile(*args):return mark(4)","tile.py"),
                ("int mark(int caption){return caption;} int tile(int& ref){return mark(4);}","tile.cpp"),
                ("def mark(caption):return caption\nmark(3)","tile.py")):
            report = query(text,file=file,literal_endpoints=True)
            self.assertFalse(report["complete"])
            self.assertNotIn("literal",kinds(report))
            self.assertEqual(report,query(text,file=file))

    def test_public_snapshot_update_and_output_caps(self):
        def source(n):
            return {"art.py":"def mark(t):return t\n"+
                    "".join(f"def tint{i}():return mark({i})\n" for i in range(n))}
        start = source(1)["art.py"].index("(t)")+1
        def ask(v):
            return v.at("art.py",start,start+1,facts="argument_sources")["facts"]["argument_sources"]
        small = Inspector(source(48),literal_endpoints=True)
        original = ask(small)
        self.assertTrue(original["complete"])
        self.assertEqual(len(original["paths"]),48)
        large = small.updated(source(74))
        clipped = ask(large)
        self.assertTrue(clipped["truncated"])
        self.assertEqual(len(clipped["paths"]),64)
        self.assertEqual(clipped["paths"][:48],original["paths"])
        clipped["paths"].clear()
        self.assertEqual(len(ask(large)["paths"]),64)
        self.assertEqual(original,ask(small))
        self.assertTrue(ask(Inspector(source(48)))["truncated"])
