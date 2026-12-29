"""Allocation identity must survive opaque effects but never a hidden rebind."""
import unittest
from unittest.mock import patch

from evaluation.quality import identity_paths as fixture
from evaluation.quality import local_identity
from jstring import Inspector
from jstring.identities import Identities


def observe(file, source, marker="paint()", view=None):
    raw = source.encode()
    start = raw.index(marker.encode())
    return (view or Inspector({file: raw})).at(
        file, start, start + len(marker.encode()), facts="identities")["facts"]["identities"]


def result(fact, a="left", b="right"):
    if not fact["complete"]:
        return "unknown"
    ids = {v["id"] for v in fact["variables"] if v["name"] in {a, b}}
    pair, = [p for p in fact["pairs"] if {p["left"], p["right"]} == ids]
    return pair["relation"]


class IdentityTests(unittest.TestCase):
    def test_correlation_across_branches(self):
        for file in fixture.FILES:
            for a, b, label in [
                (("a", "b"), ("b", "a"), "distinct"),
                (("a", "b"), ("fresh", "left"), "may"),
                (("b", "b"), ("fresh", "left"), "must"),
                (("fresh", "fresh"), ("a", "fresh"), "distinct"),
            ]:
                with self.subTest(file=file, a=a, b=b):
                    stmt = "return left" if file == "a.py" else "return left;"
                    row = observe(file, fixture.render(file, a, b), stmt)
                    self.assertEqual(fixture.expected(a, b), label)
                    self.assertEqual(result(row), label, row)
                    self.assertEqual(fixture.relation(row, "identities"), label)
                    self.assertEqual(local_identity.prediction(row, "left", "right"),
                                     "distinct" if label == "distinct" else "alias")

    def test_heap_writes_and_fresh_references_have_different_lifetimes(self):
        for postfix, expect in [("change(left);", "must"), ("left.item = unknown();", "must"),
                                ("right = new View(left);", "distinct"),
                                ("right = unknown();", "unknown"),
                                ("right = left.item;", "unknown"),
                                ("right = (View) (left);", "must")]:
            src = "class View { void f(){ View left = new View(), right = left;" + postfix + "paint(); }}"
            row = observe("View.java", src)
            self.assertEqual(result(row), expect, row)

    def test_hazards_never_create_distinctness(self):
        for file, source in [
            ("a.js", "function f(x){ let left=x, right={}; paint(); }"),
            ("a.js", "function f(){ let left={}, right={}; eval(''); paint(); }"),
            ("a.js", "function f(){ let left={}, right={}; work(right=left); paint(); }"),
            ("a.js", "function f(){ let left={}, right={}; function g(){right=left;} g(); paint(); }"),
            ("a.py", "def f():\n    left=[]\n    right={}\n    mutate(right := left)\n    paint()"),
            ("A.java", "class A { void f(){ Object left=new A(), right=new A();"
                       "try { right=left; } catch (Exception e) {} paint(); }}"),
            ("A.java", "class A { void f(){ Object left=new A(), right=new A();"
                       "Object z = new A(right=left); paint(); }}"),
            ("a.cpp", "void f(){ int left=3,right=4; paint(); }"),
        ]:
            with self.subTest(file=file, source=source):
                row = observe(file, source)
                self.assertEqual(result(row), "unknown", row)

    def test_lexical_scope_and_ternary(self):
        source = ("function f(flag){const left={}; let right=left;"
                  "{ let right=flag ? left : {}; inner(); } paint();}")
        inner = observe("a.js", source, "inner()")
        self.assertEqual(sum(v["name"] == "right" for v in inner["variables"]), 2)
        self.assertEqual(local_identity.prediction(inner, "left", "right"), "unmatched")
        outer = observe("a.js", source)
        self.assertEqual(result(outer), "must")
        self.assertEqual(sum(v["name"] == "right" for v in outer["variables"]), 1)
        for flag, want in (("flag", "may"), ("true", "must"), ("false", "distinct")):
            src = "function f(flag){let left={},right=" + flag + "?left:{};paint();}"
            self.assertEqual(result(observe("a.js", src)), want)

    def test_prefix_never_reads_later_loops_and_caps_alternatives(self):
        src = ("function f(b){ let left={}, right=left; paint();"
               "while(b){right={};} after(); }")
        for order in (("paint()", "after()"), ("after()", "paint()")):
            view = Inspector({"a.js": src})
            answers = {k: observe("a.js", src, k, view) for k in order}
            self.assertEqual(result(answers["paint()"]), "must")
            self.assertFalse(answers["after()"]["complete"])
            self.assertIn("cyclic", answers["after()"]["reasons"][0])
        guards = "".join(f"let x{i}=flags[{i}]?a:b;" for i in range(7))
        src = "function f(flags){ let a={},b={};" + guards + "paint();}"
        row = observe("a.js", src)
        self.assertFalse(row["complete"])
        self.assertIn("limit", row["reasons"][0])
        self.assertFalse(row["pairs"])

    def test_identity_cache_is_snapshot_local(self):
        file = "a.py"
        source = "def f():\n    left={}\n    right=left\n    paint()"
        old = Inspector({file: source})
        new_source = source.replace("right=left", "right={}")
        new = old.updated({file: new_source})
        before = observe(file, source, view=old)
        self.assertEqual(result(before), "must")
        self.assertEqual(result(observe(file, new_source, view=new)), "distinct")
        with patch.object(Identities, "_project", side_effect=AssertionError):
            self.assertEqual(observe(file, source, view=old), before)
        self.assertEqual(observe(file, new_source, view=new), observe(file, new_source))

    def test_disagreements_and_failed_pairings_are_visible(self):
        for a, b, outcome in [("alias", "distinct", "unknown"), ("distinct", "alias", "unknown"),
                              ("alias", "unknown", "alias"), ("unknown", "distinct", "distinct"),
                              ("unmatched", "alias", "unmatched"), ("alias", "error", "error")]:
            self.assertEqual(local_identity.combine(a, b), outcome)
