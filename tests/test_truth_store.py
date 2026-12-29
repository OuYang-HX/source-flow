"""Statement order, allocation identity and conservative path joins."""
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector


class StoreTests(TestCase):
    def probe(self, ext, source, verdict=None, *, conditional=False):
        before, expr, rest = source.split("@")
        file = "Frame." + ext
        start = len(before.encode())
        facts = Inspector({file: before+expr+rest}).at(
            file, start, start+len(expr.encode()), facts="truth")["facts"]["truth"]
        self.assertEqual(facts["complete"], verdict is not None, facts)
        if verdict is not None:
            self.assertEqual(facts["verdict"], "always-true" if verdict else "always-false", facts)
            self.assertEqual(facts["assumptions"], ["normal evaluation"] if conditional else [])
        else:
            self.assertEqual(facts["verdict"], "unknown")
        return facts

    def test_alias_field_update_and_separate_saved_scalar(self):
        for ext in ("js", "ts", "tsx", "ets"):
            self.probe(ext, "function f(){const a={n:1}; let b=a; a.n=0; return @b.n@;}", False)
            self.probe(ext, "function f(){const a={n:1}; let b=a; let c=b.n; a.n=0; return @c@;}", True)
            self.probe(ext, "function f(){let a={n:1}, b={p:a}; delete a.n; return @b.p.n@;}", False)
            self.probe(ext, "function f(){let a={n:1}, b=a; a={n:0}; return @b.n@;}", True)
            self.probe(ext, "function f(){let a={n:1}, b=a; modify(a); return @b.n@;}")
        self.probe("py", "def f():\n a=[True]\n b=a\n del b[0]\n return @a@", False)
        self.probe("py", "def f():\n a={'v': 1}\n b=a\n a['v']=0\n return @b['v']@", False)

    def test_multiple_assignments_evaluate_rhs_once(self):
        self.probe("py", "def f():\n a,b=1,0\n a,b=b,a\n return @b and not a@", True)
        self.probe("py", "def f():\n a=b=[0]\n b[0]=1\n return @a[0]@", True)
        self.probe("js", "function f(){let a=0,b=1; [b,a]=[a,b]; return @b || !a@;}", False)
        self.probe("js", "function f(){let [x,[y,z]]=[0,[1,2]]; return @y+z===3@;}", True)
        self.probe("ts", "function f(){a=3;var a;const [b]=[a];return @b@;}", True)
        self.probe("js", "function f(){const a=0;a=1;return @a@;}")

    def test_same_site_multiple_uses_and_distinct_allocations(self):
        self.probe("py", "def f():\n a=[]\n b=a\n return @a is b@", True)
        self.probe("py", "def f():\n a=[]\n b=[]\n return @a is b@", False)
        self.probe("py", "def f():\n a=(1,)\n return @a is (1,)@")
        self.probe("js", "function f(){ const a=[]; let b=a; return @a===b@; }", True)
        self.probe("py", "def f():\n a=[0,1]\n b=a\n b[-1]=0\n return @a[1]@", False)
        self.probe("js", "function f(){const a=[1], b=a; b[1]=2; return @a.length===2@;}")

    def test_alias_joins_keep_all_truth_and_exception_paths(self):
        self.probe("js", "function f(p){const a={x:0}, b=a; if(p)b.x=1; return @a.x@;}")
        self.probe("js", "function f(p){const a={x:0}, b=a; if(p)b.x=1; return @!p || a.x@;}", True)
        self.probe("py", "def f(p):\n a=[1]\n b=a\n if p: del a[0]\n return @b[0]@", True, conditional=True)
        self.probe("js", "function f(k){const a={x:0}, b=a; b[k]=1; return @a.x@;}")
        self.probe("js", "function f(g){const a={x:0}, b=a; if(g){let a={}; b.x=1;} return @a.x@;}")
        self.probe("js", "function f(g){const a={x:0}, b=a; while(g){b.x=1;} return @a.x@;}")

    def test_closure_boundary(self):
        self.probe("py", "def f():\n a=1\n def show():\n  return @a@\n a=0\n return show", False)
        self.probe("js", "function f(){let x=0;return function x(){return @x@;};}", True)
        self.probe("js", "function f(){let a=0;function g(){return @a@;} a=1;return g;}", True)
        self.probe("js", "function f(){let a=0;function g(){return @a@;} leak(g);a=1;return g;}")
        self.probe("py", "def f():\n a=1\n def show():\n  return @a@\n leak(show)\n a=0\n return show")

    def test_set_algebra_and_unknown_container_identity(self):
        for expr, result in (("{2, 4} & {3}", False), ("{1,4} - {4}", True),
                             ("{2} ^ {2}", False), ("{2, 1} == {1, 2}", True),
                             ("{1} | {2}", True), ("{1} < {2,1}", True)):
            self.probe("py", "r = @"+expr+"@", result)
        for container in ("[x]", "{x}", "{x:2}"):
            self.probe("py", "def f():\n x=1e999-1e999\n return @x in "+container+"@")

    def test_limits_do_not_publish_partial_results(self):
        s = "function f(){const x={v:1}, y=x; y.v=0; return @x.v@;}"
        for name in ("_MAX_STATEMENTS", "_MAX_OBJECTS", "_MAX_ITEMS"):
            with self.subTest(name=name), patch("jstring.truth_store."+name, 0):
                self.probe("js", s)
        with patch("jstring.truth._MAX_STEPS", 5):
            self.assertLessEqual(self.probe("js", s)["steps"], 5)
        text = "function f(){let x=0;" + ";"*5000 + "return function(){let [a]=[x];return @a@;};}"
        self.probe("js", text)

    def test_implicit_and_external_bindings(self):
        self.probe("py", "if not bool: len=0\n@len@")
        self.probe("py", "len=0\nif bool: del len\n@len@")
        self.probe("js", "function f(){var arguments;return @arguments@;}")
        self.probe("js", "function f(){let arguments=0;return function(){return @arguments@;};}")
        self.probe("js", "var x; let [a]=[x]; @a@;")
