"""General binding and conditional-completion invariants for public queries."""
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector


def probe(source, ext):
    before, term, after = source.split("@")
    file = "Snapshot." + ext
    a = len(before.encode())
    return Inspector({file: before + term + after}).at(
        file, a, a + len(term.encode()), facts="truth")["facts"]["truth"]


class TruthScopeTests(TestCase):
    def asserted(self, text, ext, verdict=None, conditional=False):
        answer = probe(text, ext)
        if verdict is None:
            self.assertFalse(answer["complete"], answer)
            self.assertEqual(answer["verdict"], "unknown")
            self.assertTrue(answer["reasons"])
        else:
            self.assertTrue(answer["complete"], answer)
            self.assertFalse(answer["reasons"])
            self.assertEqual(answer["verdict"], "always-true" if verdict else "always-false")
            self.assertEqual(answer["assumptions"], ["normal evaluation"] if conditional else [])

    def test_forward_local_reference_does_not_see_outer_value(self):
        self.asserted("n = 1\ndef f():\n    t = @[n]@\n    n = 0\n", "py")
        for ext in ("js", "ts", "tsx"):
            self.asserted("function f(n) { { const t = @[n]@; let n = 2; } }", ext)
            self.asserted("function f(n) { { const t = @true || n@; let n = 2; } }", ext, True)
            self.asserted("function f() { const t = @n || 0@; var n = 2; }", ext, False)
            self.asserted("function f() { let n; const t = @n == null@; }", ext, True)

    def test_parameter_deletion_and_replacement(self):
        self.asserted("def f(a):\n    del a\n    return @(0, a)@\n", "py")
        self.asserted("def f(a):\n    del a\n    a = 5\n    return @a > 3@\n", "py", True)
        self.asserted("def f(a, b):\n    if b: del a\n    return @[a]@\n", "py", True, True)
        self.asserted("def f(a, b):\n    if b: del a\n    return @b or [a]@\n", "py", True)
        self.asserted("def f(a):\n    if a: t = 4\n    return @t < 2@\n", "py", False, True)

    def test_free_and_bound_inputs_are_distinct(self):
        self.asserted("def f(a):\n    return @a or not a@\n", "py", True)
        self.asserted("def f():\n    return @missing or not missing@\n", "py", True, True)
        self.asserted("function f(...rows) { return @rows || null.field@; }", "ts", True)
        self.asserted("function f(...xs) { return @xs === xs@; }", "js", True)
        self.asserted("def f(a):\n    return @a is a@\n", "py", True)
        self.asserted("def f(a, b):\n    return @a is b@\n", "py")

    def test_capture_and_creation_scope(self):
        self.asserted("def outer(n):\n    def inner():\n        return @[n]@\n    return inner\n", "py", True)
        self.asserted("function outer(n) { function inner() { return @[n]@; } return inner; }", "js", True)
        self.asserted("label = @lambda n=outer: None@\n", "py", True, True)
        self.asserted("def f(n):\n    return @lambda n=n: 1/0@\n", "py", True)

    def test_fresh_record_mutation_is_not_the_declaration_value(self):
        for ext in ("js", "ts"):
            self.asserted("function f(){ const t={v: 1}; delete t.v; return @t.v@; }", ext, False)
            self.asserted("function f(){ const t={v: 1}; t.v=0; return @t['v']@; }", ext, False)
            self.asserted("function f(g){ const t={v:1}; if(g)delete t.v; return @t.v@; }", ext)
            self.asserted("function f(g){ const t={v:1}; if(g)delete t.v; return @g || t.v@; }", ext, True)
            self.asserted("function f(){ const t={v: 1}; alter(t); return @t.v@; }", ext)
            self.asserted("function f(k){ const t={v: 1}; delete t[k]; return @t.v@; }", ext)

    def test_membership_and_indexing_are_separate(self):
        self.asserted("v = @None in [3, None]@", "py", True)
        self.asserted("v = @'a' not in {'a': 0}@", "py", False)
        self.asserted("v = @'a' in {a: false}@", "js", True)
        self.asserted("v = @0 in [void 0]@", "js", True)
        self.asserted("v = @({}).constructor@", "js")
        self.asserted("v = @({'__proto__': {a: 1}}).a@", "js")
        self.asserted("v = @(7, 0)[-1]@", "py", False)
        self.asserted("v = @(0, 2)[2]@", "py")
        self.asserted("v = @null?.x@", "js")
        self.asserted("v = @'🌔'.length === 2@", "js", True)

    def test_python_numeric_results(self):
        self.asserted("x = @1e400 - 1e400@", "py", True)
        self.asserted("x = @0.1 + 0.2 == 0.3@", "py", False)
        self.asserted("x = @1e-400@", "py", False)
        self.asserted("x = @1.0 / 0.0@", "py")

    def test_too_many_abstract_worlds_do_not_form_a_partial_proof(self):
        expr = "[" + ",".join(f"input{i}" for i in range(6)) + "]"
        self.asserted("x = @" + expr + "@\n", "py")
        with patch("jstring.truth._MAX_DEPTH", 2):
            self.asserted("function f(){ let n=1; let a=n; let b=a; return @b@; }", "js")
