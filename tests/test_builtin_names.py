"""Only proven names are eligible for the bounded container operations."""
import unittest

from jstring import Evaluator
from jstring.builtin_names import BuiltinNames
from jstring.structure import enclosing
from tests.test_direct_calls import locate


def length(sources):
    ev = Evaluator(sources)
    file = next(iter(sources))
    unit = enclosing(locate(ev, file, "len(xs)"))
    names = BuiltinNames(ev)
    answer = names.builtin(file, unit, "len")
    assert names.builtin(file, unit, "len") == answer
    return answer


def collection(expression, imports="", *, extra=None, members="", header="class Page"):
    source = f"package ui; {imports} {header} {{ {members} Object draw(){{return {expression};}} }}"
    ev = Evaluator({"ui/Page.java": source, **(extra or {})})
    node = locate(ev, "ui/Page.java", expression)
    names = BuiltinNames(ev)
    result = names.java_collection("ui/Page.java", node)
    assert names.java_collection("ui/Page.java", node) == result
    return result


class BuiltinNamesTests(unittest.TestCase):
    def test_python_unshadowed_module_and_function(self):
        for source in ["xs=[]\nwidth=len(xs)", "def draw(xs):return len(xs)",
                       "def other(len):return len\ndef draw(xs):return len(xs)",
                       "class Page:\n    def draw(self,xs):return len(xs)"]:
            with self.subTest(source=source):
                self.assertTrue(length({"ui.py": source}))

    def test_python_rebinding_and_dynamic_scope(self):
        draw = "def draw(xs):return len(xs)"
        for source in ["def draw(xs,len):return len(xs)", "def draw(xs):\n    n=len(xs)\n    len=measure\n    return n",
                       "def draw(xs):\n    for len in xs: pass\n    return len(xs)",
                       "def draw(xs):\n    eval(expr)\n    return len(xs)",
                       "def draw(xs):\n    def inner():return len(xs)\n    return inner()",
                       "def len(xs):return 8\n" + draw, "len=other\n" + draw, "ｌｅｎ=measure\n" + draw,
                       "from metrics import gap as len\n" + draw, "from metrics import *\n" + draw,
                       "import builtins\nbuiltins.len=other\n" + draw,
                       "globals()['len']=other\n" + draw, draw + "\nlen=other"]:
            with self.subTest(source=source):
                self.assertFalse(length({"ui.py": source}))

    def test_go_local_file_and_package_names(self):
        draw = "func draw(xs []int) int {return len(xs)}"
        page = "package ui\n" + draw
        lib = "package ui\nfunc len(xs []int)int{return 2}"
        self.assertTrue(length({"ui/page.go": page, "elsewhere/lib.go": lib}))
        self.assertTrue(length({"ui/page.go": page, "ui/lib.go": lib.replace("package ui", "package other")}))
        self.assertFalse(length({"ui/page.go": page, "ui/lib.go": lib}))
        self.assertFalse(length({"ui/page.go": page, "ui/lib.go": "package ui\nfunc len("}))
        self.assertTrue(length({"ui/page.go": 'package ui\nimport dims "layout"\n' + draw}))
        for body in ["func draw(xs []int,len func([]int)int)int{return len(xs)}",
                     "func draw(xs []int)int{len:=scale;return len(xs)}", "var len=measure\n" + draw,
                     'import . "metrics"\n' + draw, 'import len "metrics"\n' + draw,
                     'import "metrics"\n' + draw, "type len int\n" + draw]:
            with self.subTest(body=body):
                self.assertFalse(length({"ui/page.go": "package ui\n" + body}))

    def test_java_explicit_import_and_qualified_empty_constructors(self):
        for name, args, expected in [("ArrayList", "Integer", "list"), ("HashMap", "String,Integer", "map")]:
            for generic in ["", "<>", "<" + args + ">"]:
                expression = f"new {name}{generic}()"
                with self.subTest(expression=expression):
                    self.assertEqual(collection(expression, "import java.util." + name + ";"), expected)
                    self.assertEqual(collection(f"new java.util.{name}{generic}()"), expected)
                    self.assertIsNone(collection(expression))
                    self.assertIsNone(collection(expression, "import java.util.*;"))
                    self.assertIsNone(collection(expression, "import layout." + name + ";"))

    def test_java_declarations_errors_and_shadowing(self):
        imports, call = "import java.util.ArrayList;", "new ArrayList<>()"
        for expr in ["new ArrayList<>(2)", "new ArrayList<>(){}", "new ArrayList<Integer,String>()",
                     "new List<>()", "new other.ArrayList<>()"]:
            with self.subTest(expr=expr):
                self.assertIsNone(collection(expr, imports))
        for other in ["package ui; class ArrayList {}", "package java.util; class ArrayList {}",
                      "package ui; class Broken {"]:
            with self.subTest(other=other):
                self.assertIsNone(collection(call, imports, extra={"ui/Other.java": other}))
        self.assertIsNone(collection(call, imports, members="class ArrayList {}"))
        self.assertIsNone(collection(call, imports, header="class Page<ArrayList>"))
        self.assertIsNone(collection(call, imports, header="class Page extends Theme"))
        self.assertIsNone(collection("new java.util.ArrayList<>()", members="int java;"))
        src = "import java.util.ArrayList; class Page {Object draw(){class ArrayList{} return " + call + ";}}"
        ev = Evaluator({"Page.java": src})
        self.assertIsNone(BuiltinNames(ev).java_collection("Page.java", locate(ev, "Page.java", call)))

    def test_snapshot_identity_limits_and_unknown_names(self):
        code = "def draw(xs):return len(xs)"
        ev = Evaluator({"ui.py": code})
        unit = enclosing(locate(ev, "ui.py", "len(xs)"))
        names = BuiltinNames(ev)
        self.assertTrue(names.builtin("ui.py", unit, "len"))
        self.assertFalse(names.builtin("ui.py", unit, "sum"))
        self.assertFalse(names.builtin("other.py", unit, "len"))
        self.assertFalse(BuiltinNames(Evaluator({"ui.py": code})).builtin("ui.py", unit, "len"))
        self.assertFalse(length({"ui.py": code + "\npass" * 18000}))
        java = "class Page {Object draw(){return new java.util.HashMap<>();}}"
        ev = Evaluator({"Page.java": java})
        node = locate(ev, "Page.java", "new java.util.HashMap<>()")
        self.assertEqual(BuiltinNames(ev).java_collection("Page.java", node), "map")
        self.assertIsNone(BuiltinNames(Evaluator({"Page.java": java})).java_collection("Page.java", node))
        update = ev.updated({"Page.java": java, "Broken.java": "class Broken {"})
        self.assertIsNone(BuiltinNames(update).java_collection("Page.java", node))
