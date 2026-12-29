"""Source-only direct calls in small layout calculations and UI updates."""
import unittest
from dataclasses import FrozenInstanceError

from jstring import Evaluator
from jstring.direct_calls import DirectCalls, Target, Unresolved, arguments, parameters


def locate(ev, file, expression):
    root = ev.root_of(file)
    if not root:
        raise AssertionError(ev.source_error(file))
    data = expression.encode()
    pos = root.text.rindex(data) + root.start_byte
    node = ev.exact_node(file, pos, pos + len(data))
    if node is None:
        raise AssertionError((file, expression))
    return node


def resolve(files, expression, **options):
    file = next(iter(files))
    ev = Evaluator(files)
    return DirectCalls(ev, **options).resolve(file, locate(ev, file, expression))


class TestDirectCalls(unittest.TestCase):
    def rejected(self, files, expression):
        with self.assertRaises(Unresolved) as ctx:
            resolve(files, expression)
        self.assertNotIn(expression, str(ctx.exception))

    def test_signatures_and_positional_nodes(self):
        for ext, source in [
            ("java", "class View { static int scale(int x, int y){return x*y;} int size(int p){return scale(p, 3);} }"),
            ("py", "def scale(x: int, y): return x*y\ndef size(p): return scale(p, 3)"),
            ("js", "function scale(x,y){return x*y;} function size(p){return scale(p, 3);}"),
            ("ts", "function scale(x:number,y:number){return x*y;} function size(p:number){return scale(p, 3);}"),
            ("tsx", "const scale = (x:number,y:number) => x*y; const size = (p:number) => <i>{scale(p, 3)}</i>;"),
            ("ets", "function scale(x:number,y:number):number{return x*y;} function size(p:number):number{return scale(p, 3);}"),
            ("go", "package ui\nfunc scale(x,y int) int {return x*y}\nfunc size(p int) int {return scale(p, 3)}"),
            ("rs", "fn scale(x:i32, y:i32)->i32 {x*y} fn size(p:i32)->i32 {scale(p, 3)}"),
            ("c", "int scale(int x,int y){return x*y;} int size(int p){return scale(p, 3);}"),
            ("cpp", "int scale(int x,int y){return x*y;} int size(int p){return scale(p, 3);}"),
        ]:
            with self.subTest(ext=ext):
                file = "view." + ext
                ev = Evaluator({file: source})
                node = locate(ev, file, "scale(p, 3)")
                result = DirectCalls(ev).resolve(file, node)
                self.assertIsInstance(result, Target)
                self.assertEqual(result.file, file)
                self.assertEqual(result.params, parameters(result.unit, ext))
                self.assertEqual(result.arguments, arguments(node, ext))
                self.assertEqual(tuple(x.text for x in result.params), (b"x", b"y"))
                self.assertEqual(tuple(x.text for x in result.arguments), (b"p", b"3"))
                with self.assertRaises(FrozenInstanceError):
                    result.params = ()

    def test_declarations_and_arguments_without_runtime_bindings(self):
        self.rejected({"a.go": "package ui\nfunc init(){}\nfunc show(){init()}"}, "init()")
        self.rejected({"a.go": "package ui\nfunc _(n int){}\nfunc show(){_(1)}"}, "_(1)")
        call = "pair(#[cfg(test)] 4)"
        self.rejected({"a.rs": "fn pair(x:i32,y:i32)->i32{x+y} fn view()->i32{" + call + "}"}, call)
        normal = resolve({"a.go": "package ui\nfunc init(){}\nfunc initial(){}\nfunc f(){initial()}"},
                         "initial()")
        self.assertEqual(normal.arguments, ())

    def test_java_explicit_owner_and_static_import(self):
        for imports, call in [
            ("import ui.Dimensions;", "Dimensions.scale(p)"),
            ("import static ui.Dimensions.scale;", "scale(p)"),
            ("", "ui.Dimensions.scale(p)"),
        ]:
            with self.subTest(call=call):
                result = resolve({
                    "View.java": f"package app; {imports} class View {{ int size(int p) {{return {call};}} }}",
                    "Dimensions.java": "package ui; public class Dimensions {public static int scale(int x){return 2*x;} }",
                    "Other.java": "package other; class Dimensions {static int scale(int x){return x;} }",
                }, call)
                self.assertEqual(result.file, "Dimensions.java")

    def test_java_treat_ambiguity_shadowing_and_instances_as_unknown(self):
        library = "class Sizes { static int scale(int x){return 2*x;} }"
        for source, call in [
            ("class View {int size(){return scale(2);}}", "scale(2)"),
            ("class View {int scale(int x){return x;} int size(){return scale(2);}}", "scale(2)"),
            ("class View extends Base {int size(){return Sizes.scale(2);}}", "Sizes.scale(2)"),
            ("class View {int size(Sizes Sizes){return Sizes.scale(2);}}", "Sizes.scale(2)"),
            ("class View {Sizes Sizes; int size(){return Sizes.scale(2);}}", "Sizes.scale(2)"),
            ("class View {int size(){return new Sizes().scale(2);}}", "new Sizes().scale(2)"),
            ("class View {static int scale(int... x){return 1;} int size(){return scale(2);}}", "scale(2)"),
            ("class View {static <T> int scale(T x){return 1;} int size(){return scale(2);}}", "scale(2)"),
            ("class View {static int scale(int x){return x;} static int scale(){return 1;} int size(){return scale(2);}}", "scale(2)"),
        ]:
            with self.subTest(source=source):
                self.rejected({"View.java": source, "Sizes.java": library}, call)

    def test_python_relative_sibling_and_local_import(self):
        for prefix, call in [
            ("from .dims import scale as zoom\ndef size(p): ", "zoom(p)"),
            ("import dims as d\ndef size(p): ", "d.scale(p)"),
            ("from . import dims\ndef size(p): ", "dims.scale(p)"),
            ("def size(p):\n    from dims import scale\n    ", "scale(p)"),
        ]:
            with self.subTest(call=call):
                found = resolve({"ui/view.py": prefix + "return " + call,
                                 "ui/dims.py": "def scale(x): return x*2",
                                 "other/dims.py": "def scale(x): return x"}, call)
                self.assertEqual(found.file, "ui/dims.py")

    def test_python_unstable_bindings_and_signatures(self):
        for source, call in [
            ("def size(): return scale(2)", "scale(2)"),
            ("from dims import *\ndef size(): return scale(2)", "scale(2)"),
            ("from dims import scale\ndef size(scale): return scale(2)", "scale(2)"),
            ("from dims import scale\ndef size():\n    value=scale(2)\n    scale=other\n    return value", "scale(2)"),
            ("import dims\ndims.scale=other\nresult=dims.scale(2)", "dims.scale(2)"),
            ("def scale(x): return x\nscale=other\nresult=scale(2)", "scale(2)"),
            ("@theme\ndef scale(x): return x\nresult=scale(2)", "scale(2)"),
            ("async def scale(x): return x\nresult=scale(2)", "scale(2)"),
            ("def scale(x): yield x\nresult=scale(2)", "scale(2)"),
            ("def scale(x=2): return x\nresult=scale(2)", "scale(2)"),
            ("def scale(x): return x\nresult=scale(x=2)", "scale(x=2)"),
            ("def scale(x): return x\nresult=scale(*sizes)", "scale(*sizes)"),
            ("def scale(x): return x\nresult=scale(**sizes)", "scale(**sizes)"),
            ("def scale(x): return x\nresult=scale()", "scale()"),
        ]:
            with self.subTest(source=source):
                self.rejected({"view.py": source, "dims.py": "def scale(x): return x*2"}, call)

    def test_relative_module_alias_namespace_and_default(self):
        for prefix, call in [
            ("import {resize as setSize} from './dims';", "setSize(panel, 3)"),
            ("import * as ui from './dims';", "ui.resize(panel, 3)"),
            ("import resizePanel from './dims';", "resizePanel(panel, 3)"),
        ]:
            with self.subTest(call=call):
                result = resolve({
                    "ui/view.tsx": prefix + " function render(panel: Panel){ " + call + "; }",
                    "ui/dims.ts": "export function resize(p: Panel, n:number){ p.width=n; p.height=n; } export default resize;",
                    "ui/extra.js": "export function resize(p,n){p.radius=n;}",
                }, call)
                self.assertEqual(result.file, "ui/dims.ts")
                self.assertEqual([p.text for p in result.params], [b"p", b"n"])

    def test_module_functions_and_temporal_binding(self):
        for declaration in ["const scale = x => x*2;", "const scale = function(x){return x*2;};",
                            "function scale(x){return x*2;}"]:
            result = resolve({"view.js": declaration + " const width=scale(3);"}, "scale(3)")
            self.assertEqual(result.params[0].text, b"x")
        self.rejected({"view.js": "const width=scale(3); const scale=x=>x*2;"}, "scale(3)")

    def test_ecma_ambiguous_or_non_module(self):
        for source, call in [
            ("const width=scale(2);", "scale(2)"),
            ("import {scale} from 'dims'; const width=scale(2);", "scale(2)"),
            ("import type {scale} from './dims'; const width=scale(2);", "scale(2)"),
            ("import * as ui from './dims'; function draw(ui){return ui.scale(2);}", "ui.scale(2)"),
            ("import * as ui from './dims'; const width=ui?.scale(2);", "ui?.scale(2)"),
            ("const ui={scale(x){return x;}}; const width=ui.scale(2);", "ui.scale(2)"),
            ("function scale(x){return x;} scale=other; const width=scale(2);", "scale(2)"),
            ("function scale(x){return x;} function draw(scale){return scale(2);}", "scale(2)"),
            ("function scale(x){return x;} function draw(){ const scale=other; return scale(2);}", "scale(2)"),
            ("function scale(x){return x;} const width=scale?.(2);", "scale?.(2)"),
            ("function scale(x){return x;} const width=scale(...sizes);", "scale(...sizes)"),
            ("function scale(x=1){return x;} const width=scale(2);", "scale(2)"),
            ("function scale(x?:number){return x;} const width=scale(2);", "scale(2)"),
            ("function scale(...xs){return xs;} const width=scale(2);", "scale(2)"),
            ("function scale<T>(x:T){return x;} const width=scale(2);", "scale(2)"),
            ("function scale(x:number):number; function scale(x){return x;} const width=scale(2);", "scale(2)"),
        ]:
            with self.subTest(source=source):
                self.rejected({"view.ts": source, "dims.ts": "export const scale=x=>x;"}, call)
        self.rejected({"view.ts": "import {scale} from './dims'; const width=scale(2);",
                       "dims.ts": "export const scale=x=>x;", "dims.js": "export const scale=x=>x;"}, "scale(2)")

    def test_go_package_and_duplicates(self):
        page = "package ui\nfunc draw() int {return scale(2)}"
        lib = "package ui\nfunc scale(x int) int {return x*2}"
        sources = {"ui/view.go": page, "ui/dims.go": lib, "other/dims.go": lib,
                   "ui/other.go": lib.replace("package ui", "package other")}
        self.assertEqual(resolve(sources, "scale(2)").file, "ui/dims.go")
        self.rejected(dict(sources, **{"ui/copy.go": lib}), "scale(2)")
        self.rejected({"ui/view.go": page, "other/dims.go": lib}, "scale(2)")
        self.rejected({"ui/view.go": page.replace("package ui", 'package ui\nimport . "other"'),
                       "ui/dims.go": lib}, "scale(2)")

    def test_native_unknown_bindings(self):
        for file, source, call in [
            ("view.cpp", "int scale(int x){return x;} float scale(float x){return x;} int draw(){return scale(2);}", "scale(2)"),
            ("view.cpp", "int scale(int x=3){return x;} int draw(){return scale(2);}", "scale(2)"),
            ("view.c", "#define scale offset\nint scale(int x){return x;} int draw(void){return scale(2);}", "scale(2)"),
            ("view.c", "int scale(int x){return x;} int draw(int scale){return scale(2);}", "scale(2)"),
            ("view.rs", "fn scale(x:i32)->i32 {x} fn draw()->i32 {let scale=other; scale(2)}", "scale(2)"),
            ("view.rs", "fn scale<T>(x:T)->T {x} fn draw()->i32 {scale(2)}", "scale(2)"),
            ("view.go", "package ui\nfunc scale(x int)int{return x}\nfunc draw(scale func(int)int)int{return scale(2)}", "scale(2)"),
            ("view.go", "package ui\nfunc scale(x int)int{return x}\nfunc draw()int{return scale(items...)}", "scale(items...)"),
        ]:
            with self.subTest(file=file, source=source):
                self.rejected({file: source}, call)

    def test_isolated_snapshot_cache_and_node_identity(self):
        sources = {"view.py": "from dims import scale\nwidth = scale(3)", "dims.py": "def scale(x): return x*2"}
        ev = Evaluator(sources)
        node = locate(ev, "view.py", "scale(3)")
        index = DirectCalls(ev)
        first = index.resolve("view.py", node)
        for _ in range(100):
            self.assertIs(first, index.resolve("view.py", node))
        with self.assertRaises(Unresolved):
            index.resolve("dims.py", node)
        updated = ev.updated({**sources, "dims.py": "def scale(x, y): return x*y"})
        with self.assertRaises(Unresolved):
            DirectCalls(updated).resolve("view.py", node)
        with self.assertRaises(Unresolved):
            DirectCalls(Evaluator(sources)).resolve("view.py", node)
        self.assertIs(first, index.resolve("view.py", node))

    def test_no_cold_index_before_resolution_and_family_budget(self):
        ev = Evaluator({"view.py": "def scale(x): return x\nwidth = scale(3)",
                        "extra.js": "const width=0;\n" * 100})
        node = locate(ev, "view.py", "scale(3)")
        count = ev.root_of("view.py").descendant_count
        calls = DirectCalls(ev, max_nodes=count)
        self.assertEqual(calls._groups, {})
        self.assertEqual(calls.resolve("view.py", node).file, "view.py")
        self.assertEqual(set(calls._groups), {"python"})
        limited = DirectCalls(ev, max_nodes=count-1)
        for _ in range(2):
            with self.assertRaisesRegex(Unresolved, "index limit"):
                limited.resolve("view.py", node)
        for n in [True, -1, 2.5]:
            with self.assertRaises(Unresolved):
                DirectCalls(ev, max_nodes=n)

    def test_standalone_helpers_reject_bad_shapes(self):
        ev = Evaluator({"view.py": "width = 1"})
        root = ev.root_of("view.py")
        for helper in [parameters, arguments]:
            for language in ["py", "unknown", "sql"]:
                with self.assertRaises(Unresolved):
                    helper(root, language)

    def test_bounded_argument_count(self):
        args = ",".join("1" for _ in range(65))
        self.rejected({"view.py": "def scale(x): return x\nwidth = scale(" + args + ")"}, "scale(" + args + ")")

    def test_implicit_and_nonlocal_shadowing(self):
        for file, source in [
            ("view.js", "function scale(x){return x;} if (show) {var scale=other;} const width=scale(2);"),
            ("view.js", "function scale(x){return x;} var {scale}=theme; const width=scale(2);"),
            ("view.js", "function scale(x){return x;} {let scale=other; function render(){return scale(2);}}"),
            ("view.ts", "declare function scale(x:string):string; function scale(x){return x;} const width=scale(2);"),
            ("view.go", "package ui\nfunc scale(x int) int {return x}\nfunc draw() int {type scale int; return int(scale(2))}"),
            ("view.rs", "fn scale(x:i32)->i32 {x} fn draw()->i32 {use other::scale; scale(2)}"),
            ("view.cpp", "int scale(int x){return x;} int draw(){using other::scale; return scale(2);}"),
            ("view.c", "int scale(int x){return x;} int setup(){\n#define scale other\nreturn 3;} int draw(){return scale(2);}"),
        ]:
            with self.subTest(file=file, source=source):
                self.rejected({file: source}, "scale(2)")
        self.rejected({"view.js": "function arguments(x){return x;} function render(){return arguments(2);}"},
                      "arguments(2)")

    def test_shared_local_index_for_multiple_calls(self):
        from jstring.inspection import Inspector
        ev = Evaluator({"view.js": "function scale(x){return x*2;} function draw(){return scale(2)+scale(3);}"})
        inspector = Inspector(ev)
        built = []

        def unit_for(node, lang):
            built.append(node)
            return inspector._unit(node, lang)

        calls = DirectCalls(ev, unit_for=unit_for)
        first = calls.resolve("view.js", locate(ev, "view.js", "scale(2)"))
        second = calls.resolve("view.js", locate(ev, "view.js", "scale(3)"))
        self.assertEqual(first.unit, second.unit)
        self.assertNotEqual(first.arguments, second.arguments)
        self.assertEqual(len(built), 1)

    def test_shared_binding_limit_fails_conservatively(self):
        ev = Evaluator({"view.js": "function scale(x){return x*2;} function draw(){return scale(2);}"})

        def capped_unit(node, lang):
            raise ValueError("private implementation detail")

        with self.assertRaisesRegex(Unresolved, "^direct call binding limit exceeded$"):
            DirectCalls(ev, unit_for=capped_unit).resolve("view.js", locate(ev, "view.js", "scale(2)"))

    def test_rebound_imports_normalized_names_and_qualified_callers(self):
        self.rejected({"ui.ts": "import {scale} from './sizes'; scale=other; const width=scale(2);",
                       "sizes.ts": "export const scale=x=>x;"}, "scale(2)")
        self.rejected({"ui.ts": "const scale=x=>x; scale=other; const width=scale(2);"}, "scale(2)")
        self.rejected({"ui.go": 'package ui\nimport scale "other"\nfunc draw()int{return scale(2)}',
                       "sizes.go": "package ui\nfunc scale(x int)int{return x}"}, "scale(2)")
        self.rejected({"ui.cpp": "int scale(int x){return x;} int View::draw() {return scale(2);}"}, "scale(2)")
        self.rejected({"ui.py": "def scale(K,K): return K\nwidth=scale(1,2)"}, "scale(1,2)")
        self.rejected({"ui.rs": "fn scale(x:i32,r#x:i32)->i32{x} fn main(){scale(1,2);}"}, "scale(1,2)")

    def test_module_redirect_cycle_and_duplicate_paths(self):
        self.rejected({"view.js": "import {scale} from './first'; const width=scale(2);",
                       "first.js": "import {scale} from './second'; export {scale};",
                       "second.js": "import {scale} from './first'; export {scale};"}, "scale(2)")
        self.rejected({"view.py": "from dims import scale\nwidth = scale(2)",
                       "./dims.py": "def scale(x): return x", "dims.py": "def scale(x): return x*2"}, "scale(2)")

    def test_obviously_dynamic_calls_skip_the_cold_group_index(self):
        ev = Evaluator({"view.js": "const size = theme()(2);"})
        calls = DirectCalls(ev)
        with self.assertRaises(Unresolved):
            calls.resolve("view.js", locate(ev, "view.js", "theme()(2)"))
        self.assertEqual(calls._groups, {})

    def test_java_non_overridable_same_instance(self):
        for prefix, modifiers in [("", "private"), ("", "public final"), ("final", "public")]:
            for call in ["scale(2)", "this.scale(2)"]:
                with self.subTest(prefix=prefix, modifiers=modifiers, call=call):
                    source = (f"{prefix} class View {{ {modifiers} int scale(int x){{return 2*x;}}"
                              f"int width(){{return {call};}} }}")
                    target = resolve({"View.java": source}, call)
                    self.assertEqual(target.file, "View.java")
                    self.assertEqual(target.unit.child_by_field_name("name").text, b"scale")
                    self.assertEqual([p.text for p in target.params], [b"x"])
        src = "class View {private void resize(int x){} View(){this.resize(2);} }"
        self.assertEqual(resolve({"View.java": src}, "this.resize(2)").arguments[0].text, b"2")

    def test_java_instance_requires_receiver_and_current_object(self):
        private = "private int scale(int x){return x;}"
        for declaration, body, call in [
            (private, "static int width(){return scale(2);}", "scale(2)"),
            (private, "static int width(){return this.scale(2);}", "this.scale(2)"),
            (private, "static int width=scale(2);", "scale(2)"),
            (private, "static { scale(2); }", "scale(2)"),
            (private, "int width(View other){return other.scale(2);}", "other.scale(2)"),
            (private, "int width(){return View.scale(2);}", "View.scale(2)"),
            (private, "View(){this(scale(2));} View(int n){}", "scale(2)"),
            (private + " private int scale(){return 1;}", "int width(){return this.scale(2);}", "this.scale(2)"),
            ("public int scale(int x){return x;}", "int width(){return this.scale(2);}", "this.scale(2)"),
            ("private native int scale(int x);", "int width(){return scale(2);}", "scale(2)"),
            ("private <T> int scale(T x){return 3;}", "int width(){return this.scale(2);}", "this.scale(2)"),
        ]:
            with self.subTest(declaration=declaration, body=body):
                self.rejected({"View.java": f"class View {{ {declaration} {body} }}"}, call)
        self.rejected({"View.java": f"class View extends Base {{ {private} int width(){{return this.scale(2);}} }}"},
                      "this.scale(2)")

    def test_missing_malformed_and_nested_calls_are_controlled(self):
        good = Evaluator({"view.py": "def scale(x): return x\nwidth=scale(2)"})
        node = locate(good, "view.py", "scale(2)")
        for ev in [Evaluator({}), Evaluator({"view.py": "def scale("}), Evaluator({"view.py": b"\xff"})]:
            with self.assertRaises(Unresolved):
                DirectCalls(ev).resolve("view.py", node)
        for candidate in [None, good.root_of("view.py"), locate(good, "view.py", "2")]:
            with self.assertRaises(Unresolved):
                DirectCalls(good).resolve("view.py", candidate)
        with self.assertRaisesRegex(Unresolved, "nesting limit"):
            resolve({"view.py": "def scale(x): return x\nwidth=" + "(" * 150 + "scale(2)" + ")" * 150}, "scale(2)")
