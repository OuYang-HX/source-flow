from unittest import TestCase

from jstring import Inspector, Request
from tests.test_argument_dependency import FACT

PRE = {
    "c": "void point(int v){} void sketch(int x, int y){int a[2]={x,y};",
    "cpp": "void point(int v){} void sketch(int x, int y){int a[2]={x,y};",
    "rs": "fn point(v:i32){} fn sketch(x:i32,y:i32){let mut a=[x,y];",
    "go": "package tile\nfunc point(v int){}\nfunc sketch(x int,y int){a:=[2]int{x,y};",
}


def ask(ext, steps, arg, *, header=None, indexed=True):
    code = (header or PRE[ext]) + steps
    call = "point(" + arg + ")"
    p = "p." + ext
    start = len(code.encode())
    contract = dict(entry="sketch", inputMask=1, outputMask=1)
    if indexed:
        contract.update(storage="indexed")
    loc = Request(p, start, start + len(call), FACT, contract)
    return Inspector({p: code + call + ";}"}).decide(loc).to_dict()["answer"]["facts"][FACT]


class NativeCells(TestCase):
    def test_scalars(self):
        for ext in PRE:
            with self.subTest(lang=ext):
                a = ask(ext, "a[1]=x;a[0]=y;", "a[0]")
                self.assertEqual(a["dependencies"], [2], a)
                self.assertEqual(ask(ext, "a[0]=a[0]+y;", "a[0]")["dependencies"], [3])
                self.assertEqual(ask(ext, "", "a[0]", indexed=False)["comparison"], "unknown")

    def test_value_copy_or_shared_storage(self):
        for ext, copy in (("c", "int b[2]={a[0],a[1]};"), ("cpp", "int b[2]={a[0],a[1]};"),
                          ("rs", "let mut b=a;"), ("go", "b:=a;")):
            with self.subTest(lang=ext):
                data = ask(ext, copy+"a[0]=y;", "b[0]")
                self.assertEqual(data["dependencies"], [1], data)
                self.assertEqual(ask(ext, copy+"b[0]=y;", "a[0]")["dependencies"], [1])
        slice_ = PRE["go"].replace("[2]int", "[]int")
        self.assertEqual(ask("go", "b:=a;b[0]=y;", "a[0]", header=slice_)["dependencies"], [2])

    def test_unsupported_storage_keeps_the_question_open(self):
        for ext in PRE:
            with self.subTest(lang=ext):
                for step in ("a[2]=y;", "a[x]=y;", "a[0]+=y;"):
                    self.assertEqual(ask(ext, step, "a[0]")["comparison"], "unknown")
        for ext, step in (("rs", "let b=&mut a;"), ("go", "b:=a[:];b[0]=y;"),
                          ("go", "b:=&a;"), ("cpp", "auto b=a;b[0]=y;"), ("c", "int* b=a;b[0]=y;")):
            self.assertEqual(ask(ext, step, "a[0]")["comparison"], "unknown", ext)

    def test_native_dependent_calls_and_aliases_are_still_guarded(self):
        for step in ("int &b=a[0]; b=y;", "adjust(a[0]);", "int *p=&a[0]; *p=y;"):
            self.assertEqual(ask("cpp", step, "a[0]")["comparison"], "unknown")
        self.assertEqual(ask("cpp", "", "a[0],a[1]")["comparison"], "unknown")
        for ext in ("c", "cpp", "go"):
            self.assertEqual(ask(ext, "", "a[1]", header=PRE[ext].replace("{x,y}", "{x}"))["dependencies"], [0])

    def test_init_exclusions(self):
        for ext, init in (("go", "[2]int{1:x,0:y}"), ("rs", "[x;2]"),
                          ("c", "{[1]=x,[0]=y}")):
            old = dict(go="[2]int{x,y}", rs="[x,y]", c="{x,y}")[ext]
            self.assertEqual(ask(ext, "", "a[0]", header=PRE[ext].replace(old, init))["comparison"], "unknown")
