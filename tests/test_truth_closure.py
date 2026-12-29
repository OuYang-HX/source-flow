"""Scope and ownership boundaries for delayed observations."""
from unittest import TestCase

from jstring import Inspector


class ClosureTests(TestCase):
    def probe(self, ext, code, result=None, conditional=False):
        a, b, c = code.split("@")
        f = "Scene."+ext
        v = Inspector({f:a+b+c}).at(f, len(a.encode()), len((a+b).encode()), facts="truth")["facts"]["truth"]
        self.assertEqual(v["complete"], result is not None, v)
        if result is not None:
            self.assertEqual(v["verdict"], "always-true" if result else "always-false", v)
            self.assertEqual(v["assumptions"], ["normal evaluation"] if conditional else [], v)
        else:
            self.assertTrue(v["reasons"])

    def test_capture_time_and_parameter_time(self):
        self.probe("py", "def f():\n x=1\n g=lambda x=@x@:x\n x=0\n return g", True)
        self.probe("py", "def f():\n x=1\n g=lambda:@x@\n x=0\n return g", False)
        self.probe("py", "def f():\n x=1\n g=@lambda x=x: x@\n x=0\n return g", True)
        self.probe("py", "def f():\n x=1\n g=lambda x=x:@x@\n x=0\n return g")
        self.probe("py", "def f():\n x=0\n g=@lambda t=1//x:t@\n x=1\n return g")
        for ext in ("js", "ts", "tsx", "ets"):
            self.probe(ext, "function f(){let x=1;const g=(t=@x@)=>t;x=0;return g;}", False)
            self.probe(ext, "function f(){let x=0;const g=()=>@x@;x=1;return g;}", True)
            self.probe(ext, "function f(){let x=1;const g=(x=@x@)=>x;return g;}")
            self.probe(ext, "function f(){let x=1;const g=(x=1)=>@x@;return g;}")
            self.probe(ext, "function f(){let a=1;const g=(b=@a@,a=0)=>b;return g;}")

    def test_previous_parameter_is_an_input(self):
        self.probe("js", "function f(){ const g=(a,b=@a || !a@)=>b;return g;}", True)
        self.probe("ts", "function f(){ const g=(a,b=@a@)=>b;return g;}")
        self.probe("js", "function f(){ const g=(a,b=@a && false@)=>b;return g;}", False)

    def test_entry_storage_cannot_survive_unmodeled_assignments(self):
        for ext in ("js", "ts", "tsx"):
            self.probe(ext, "function f(x){return ()=>{const z=x; x=!x;return @z||!x@;};}")
            self.probe(ext, "function f(x){return function g(){let z=x;x=!x;return @z||!x@;};}")
            self.probe(ext, "function f(x){const z=x;arguments[0]=!x;return @z||!x@;}")
            self.probe(ext, "function f(x){x=0;arguments[0]=1;return @x@;}")
            self.probe(ext, "function f(x){let args=arguments;const z=x;args[0]=!x;return @z||!x@;}")
            self.probe(ext, "function f(x){const y=x;return @y||!x@;}", True)

    def test_capture_requires_unique_escape(self):
        self.probe("js", "function f(){let n=1;const g=()=>@n@;g();n=0;return g;}")
        self.probe("js", "function f(){let n=1;const g=()=>@n@;copy(g);n=0;return g;}")
        self.probe("py", "def f():\n x=0\n g=lambda:@x@\n k=g\n x=1\n return g")
        self.probe("py", "def f():\n x=0\n g=lambda:@x@\n x=1\n return other")
        self.probe("py", "def f():\n x={}\n g=lambda:@x@\n return g")
        self.probe("js", "function f(){let n={v:0};const g=()=>@n.v@;n.v=1;return g;}", True)
        self.probe("py", "def f():\n x=[0]\n g=lambda:@x[0]@\n x[0]=1\n return g", True)

    def test_unpack_order_and_aliases(self):
        self.probe("py", "def f():\n a=[1,0]\n a[1],b=a\n return @b@", False)
        self.probe("js", "function f(){const a=[1,0];let b;[a[1],b]=a;return @b@;}", True)
        self.probe("py", "def f():\n a=[1]\n a,a[0]=[2],0\n return @a[0]@", False)
        self.probe("js", "function f(){let x={v:1};[x,x.v]=[{v:0},2];return @x.v@;}", True)
        self.probe("js", "function f(k){const a=[1,0];let b;[a[k],b]=a;return @b@;}")
        self.probe("py", "def f(i):\n a=[1,0]\n a[i],b=a\n return @b@")

    def test_repeated_invocations_require_full_overwrites(self):
        self.probe("js", "function f(){let a={k:1},b=a;function g(){b.k=0;return @a.k@;}return g;}", False)
        self.probe("py", "def f():\n a={'k':0}\n b=a\n def g():\n  b['k']=1\n  return @a['k']@\n return g", True)
        self.probe("js", "function f(){let a={k:1};function g(){a.k=!a.k;return @a.k@;}return g;}")
        self.probe("py", "def f():\n a=[1]\n def g():\n  a[0]=not a[0]\n  return @a[0]@\n return g")
        self.probe("js", "function f(){let a={k:1};function g(){a.k=0;let t=@a.k@;leak(a);}return g;}")
        self.probe("js", "function f(){let a={k:1};function g(){a.k=0;return @a@;}return g;}")
        self.probe("js", "function f(){let a={k:1};function g(x){a[x]=0;return @a.k@;}return g;}")
