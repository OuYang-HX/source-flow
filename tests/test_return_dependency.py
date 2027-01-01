from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_queue import select
from tests.test_argument_dependency import FACT, QUEUE


def query(source, file, text, **options):
    start = source.encode().rindex(text.encode())
    args = dict(entry="tile", inputMask=1, outputMask=1, selection="return", conditions="definitions")
    return Request(file, start, start + len(text.encode()), FACT, dict(args, **options))


def answer(source, text, file="page.py", **options):
    return Inspector({file: source}).decide(query(source, file, text, **options)).to_dict()


class ReturnDependency(TestCase):
    def test_native_and_managed_return_selections(self):
        cases = {
            "java": "class P { int tile(int a, int b){return b;} }",
            "js": "function tile(a,b){return b;}",
            "ts": "function tile(a:number,b:number):number{return b;}",
            "tsx": "function tile(a:number,b:number):number{return b;}",
            "ets": "function tile(a:number,b:number):number{return b;}",
            "py": "def tile(a,b): return b\n",
            "c": "int tile(int a, int b) {return b;}",
            "cpp": "int tile(int a, int b) {return b;}",
            "go": "package p\nfunc tile(a int,b int) int {return b}\n",
            "rs": "fn tile(a:i32,b:i32)->i32{return b;}",
        }
        for ext, source in cases.items():
            with self.subTest(ext=ext):
                file = "P." + ext
                text = "return b" if ext in ("py", "go", "rs") else "return b;"
                q = query(source, file, text)
                d = Inspector({file: source}).decide(q).to_dict()
                self.assertEqual(d["reason"], "solved", d)
                data = d["answer"]["facts"][FACT]
                self.assertEqual((data["comparison"], data["dependencies"]), ("absent", [2]))
                rec = dict(file=file, ruleId="paint", text=text, range=dict(byteOffset=dict(start=q.start, end=q.end)))
                report = review(None, {file: source.encode()}, [rec], whole_match=True, facts=FACT, contract=q.contract)
                self.assertFalse(select(report, QUEUE)[0], ext)

    def test_arms_reach_and_usage(self):
        src = "def tile(x):\n    if x: return 1\n    return 2 if x else 3\n"
        first = answer(src, "return 1")["answer"]["facts"][FACT]
        self.assertEqual(first["dependencies"], [0])
        last = answer(src, "return 2 if x else 3")["answer"]["facts"][FACT]
        self.assertEqual((last["valueDependencies"], last["conditionDependencies"]), ([0], [1]))
        self.assertEqual(answer(src, "return 1", outputMask=2)["reason"], "invalid_input")
        for item in ("return x, x", "return", "return x,"):
            self.assertEqual(answer("def tile(x): " + item + "\n", item)["reason"], "unsupported", item)
        self.assertEqual(answer(src, "x")["reason"], "unsupported")

    def test_cross_procedure_return(self):
        src = "def brush(a, b): return b\ndef tile(x, y): brush(y, x)\n"
        f = answer(src, "return b")["answer"]["facts"][FACT]
        self.assertEqual((f["dependencies"], f["invocations"]), ([1], 1))
