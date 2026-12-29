"""Source-only fixtures for declaration identity and explicit argument binding."""
import json
import unittest

from jstring import Inspector
from jstring.arity import describe
from jstring.direct_calls import Unresolved
from jstring.structure import enclosing
from jstring.typed_calls import TypedCalls


def _select(view, file, expr, **kwargs):
    root = view.evaluator.root_of(file)
    assert not root.has_error, root
    start = root.start_byte + root.text.rindex(expr.encode())
    node = view.evaluator.exact_node(file, start, start + len(expr.encode()))
    resolver = TypedCalls(view.evaluator, unit_for=view._unit, **kwargs)
    return resolver, file, node, view._unit(enclosing(node), view.evaluator.language_of(file))


def _fact(file, text, expr, others=None, **kwargs):
    return describe(*_select(Inspector({file: text, **(others or {})}), file, expr, **kwargs))


def _python(signature, args):
    expr = f"scale({args})"
    return _fact("f.py", f"def scale({signature}): return 1\ndef f(): return {expr}\n", expr)


def _web(ext, signature, args):
    expr = f"scale({args})"
    return _fact("f." + ext, f"function scale({signature}){{return 1;}} function f(){{return {expr};}}", expr)


class ArityTests(unittest.TestCase):
    def known(self, row, comparison, *issues):
        self.assertTrue(row["complete"], row)
        self.assertFalse(row["reasons"])
        self.assertEqual(row["comparison"], comparison)
        self.assertEqual(row["issues"], sorted(issues))
        self.assertEqual(row["contract"], "incompatible" if issues else "compatible")
        self.assertEqual({s["role"] for s in row["evidence"]}, {"declaration", "parameters", "call", "arguments"})

    def unknown(self, row):
        self.assertFalse(row["complete"], row)
        self.assertTrue(row["reasons"])
        self.assertEqual((row["comparison"], row["contract"]), ("unknown", "unknown"))
        self.assertFalse(row["issues"])

    def test_js_mismatch_does_not_change_direct_resolution(self):
        text = "function scale(x,y){return x;} function f(){return scale(3);}"
        args = _select(Inspector({"f.js": text}), "f.js", "scale(3)")
        resolver, file, node, _ = args
        with self.assertRaisesRegex(Unresolved, "argument count mismatch"):
            resolver.resolve(file, node)
        row = describe(*args)
        self.known(row, "fewer")
        self.assertEqual((row["mode"], row["minArgs"], row["maxArgs"]), ("permissive", 0, None))
        with self.assertRaisesRegex(Unresolved, "argument count mismatch"):
            resolver.resolve(file, node)
        self.known(_web("js", "x=2", "3, 4, 5"), "more")
        self.known(_fact("f.js", "function scale(x) {return x;} scale();", "scale()"), "fewer")

    def test_typescript_optional_and_nontrailing_default(self):
        self.known(_web("ts", "x: number, y?: string", "1"), "fewer")
        self.known(_web("ts", "x=2, y: number, z=4", "undefined, 2"), "fewer")
        row = _web("ts", "x=2, y: number, z=4", "1")
        self.known(row, "fewer", "missingRequired")
        self.assertEqual((row["minArgs"], row["maxArgs"], row["maxPositional"]), (2, 3, 3))
        for params in ("this: void, x: number", "x: void", "x: string | void", "...args: number[]",
                       "{x}: {x:number}"):
            self.unknown(_web("ts", params, ""))

    def test_python_binding_and_keyword_domains(self):
        params = "x, /, base: int = 2, *, unit: int, extra=3"
        row = _python(params, "5, unit=1")
        self.known(row, "fewer")
        self.assertEqual((row["arguments"], row["keywords"], row["parameters"]), (2, 1, 4))
        self.assertEqual((row["minArgs"], row["maxArgs"], row["maxPositional"]), (2, 4, 2))
        self.known(_python(params, "x=5, unit=1"), "fewer", "positionalOnlyKeyword", "missingRequired")
        self.known(_python(params, "5, 2, 7, unit=1"), "equal", "tooManyPositional")
        self.known(_python("x, y", "2, x=4"), "equal", "duplicateBinding", "missingRequired")
        self.known(_python("x, y=1", "3, z=4"), "equal", "unexpectedKeyword")
        self.known(_python("x, *, y", "y=3, x=1"), "equal")
        self.unknown(_python("x, y", "x=1, x=2"))
        self.unknown(_python("*xs", "2, 3"))
        self.unknown(_python("x, **kwargs", "3, y=2"))
        self.unknown(_python("x", "*args"))
        self.unknown(_python("x", "**args"))

    def test_python_normalized_names_and_byte_evidence(self):
        text = "def 面积(K, 高=1): return 1\n面积(K=4)\n"
        row = _fact("f.py", text, "面积(K=4)")
        self.known(row, "fewer")
        for token in ("面积", "K", "高"):
            self.assertNotIn(token, json.dumps(row, ensure_ascii=False))
        sites = {item["role"]: item["byteOffset"] for item in row["evidence"]}
        self.assertEqual(sites["declaration"], {"start": 4, "end": 10})
        self.assertEqual(sites["call"]["end"], len(text.rstrip().encode()))

    def test_dynamic_and_shadowed_names(self):
        for source in (
            "def scale(x): return x\ndef f(scale): return scale()\n",
            "def scale(x): return x\ndef f():\n    n=scale()\n    scale=3\n    return n\n",
            "def scale(x): return x\ndef scale(): return 1\ndef f(): return scale()\n",
            "def scale(x): return x\ndef f():\n    scale.__defaults__=(2,)\n    return scale()\n",
            "@wrapper\ndef scale(x): return x\ndef f(): return scale()\n",
            "def scale(x): return x\ndef f(): return [scale() for scale in []]\n",
        ):
            self.unknown(_fact("f.py", source, "scale()"))
        for body in ("let scale=g;", "scale=g;", "globalThis.scale=g;", "eval(s);"):
            source = f"function scale(x){{return x;}} function f(){{{body} return scale();}}"
            self.unknown(_fact("f.js", source, "scale()"))
        self.unknown(_web("js", "x", "...xs"))
        self.unknown(_web("js", "...xs", "1,2"))

    def test_go_grouping_and_multi_return(self):
        head = "package p\nfunc scale(x,y int, z int) int {return 1}\n"
        row = _fact("f.go", head + "func f() int{return scale(1,2)}", "scale(1,2)")
        self.known(row, "fewer", "missingRequired")
        self.assertEqual(row["parameters"], 3)
        for arg in ("pair()", "(pair())", "((pair()))"):
            call = f"scale({arg})"
            self.unknown(_fact("f.go", head + "func pair()(int,int,int){return 1,2,3}\n"
                               + f"func f() int{{return {call}}}", call))
        for name in ("init", "_"):
            source = f"package p\nfunc {name}() {{}}\nfunc f() {{ {name}() }}"
            self.unknown(_fact("f.go", source, name + "()"))
        self.unknown(_fact("f.go", head + "func f(scale func() int)int{return scale()}", "scale()"))
        self.unknown(_fact("f.go", head + "func f()int{return scale()}", "scale()",
                           {"other.go": "package p\nfunc scale()int{return 1}"}))

    def test_rust_binding_and_conditional_arguments(self):
        head = "fn scale(x:i32)->i32{x} "
        self.known(_fact("f.rs", head + "fn f()->i32{scale(1,2)}", "scale(1,2)"),
                   "more", "tooManyPositional")
        for arg in ('#[cfg(feature="wide")] 1', '1, #[cfg(feature="wide")] 2'):
            expr = f"scale({arg})"
            self.unknown(_fact("f.rs", head + "fn f()->i32{" + expr + "}", expr))
        self.unknown(_fact("f.rs", head + "fn f()->i32{let r#scale=g; scale()}", "scale()"))
        self.unknown(_fact("f.rs", head + "fn f<const N:usize>()->i32{scale()}", "scale()"))

    def test_java_overload_selection_cannot_use_count(self):
        method = "static int scale(int x) {return x;}"
        caller = "static int f(){return scale(1);}"
        text = "class T {" + method + caller + "}"
        self.known(_fact("T.java", text, "scale(1)", {"Other.java": "class Other {" + method + "}"}), "equal")
        for extra in ("static int scale() {return 1;}", "static int scale(long x){return 1;}",
                      "static int scale(int... ns){return 1;}"):
            self.unknown(_fact("T.java", "class T {" + method + extra + caller + "}", "scale(1)"))
        self.unknown(_fact("T.java", "class T extends U {" + method + caller + "}", "scale(1)"))
        self.unknown(_fact("T.java", "class T { static int scale(int... x){return 1;}" + caller + "}", "scale(1)"))
        self.unknown(_fact("T.java", text, "scale(1)", {"Also.java": "class T {" + method + "}"}))

    def test_snapshot_boundaries_and_resource_limits(self):
        text = "def scale(x): return 1\ndef f(): return scale(1)\n"
        view = Inspector({"f.py": text})
        args = _select(view, "f.py", "scale(1)")
        row = describe(*args)
        self.known(row, "equal")
        row["evidence"][0]["byteOffset"].clear()
        self.assertTrue(describe(*args)["evidence"][0]["byteOffset"])
        edited = view.updated({"f.py": text.replace("scale(x)", "scale(x,y)")})
        revised = _select(edited, "f.py", "scale(1)")
        self.known(describe(*revised), "fewer", "missingRequired")
        self.known(describe(*args), "equal")
        self.unknown(describe(revised[0], *args[1:]))
        self.unknown(_fact("f.py", text, "scale(1)", max_nodes=0))
        self.unknown(_python("x", ", ".join("1" for _ in range(65))))
        self.unknown(_python(", ".join(f"x{i}" for i in range(65)), "1"))


if __name__ == "__main__":
    unittest.main()
