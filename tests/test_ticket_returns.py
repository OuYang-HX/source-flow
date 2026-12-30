"""All classroom examples are parsed only."""
import unittest

from jstring import Inspector
from jstring.contracts import assess


def example(ext):
    pick = "int pick(int a,int b){return b;}"
    paint = "void paint(){int x=17; int y=23; int z=pick(x,y); draw(z);}"
    if ext == "java":
        return "class Art {static " + pick + " ", "static " + paint, "}"
    if ext in {"c", "cpp"}:
        return pick + " ", paint, ""
    if ext == "go":
        return ("package art\nfunc pick(a,b int) int {return b}\n",
                "func paint(){x:=17; y:=23; z:=pick(x,y); draw(z)}", "\n")
    if ext == "rs":
        return ("fn pick(a:i32,b:i32)->i32{b}\n",
                "fn paint(){let x=17; let y=23; let z=pick(x,y); draw(z);}", "")
    if ext == "py":
        return ("def pick(a:int,b:int)->int: return b\n",
                "def paint():\n x=17\n y=23\n z=pick(x,y)\n draw(z)", "\n")
    prefix = ("function pick(a,b){return b;}" if ext == "js"
              else "function pick(a:number,b:number):number{return b;}")
    return prefix + "\n", paint.replace("void", "function").replace("int ", "let "), ""


def query(ext, changes=(), *, mode="parameters", reverse=False, view=None):
    prefix, fn, suffix = example(ext)
    for old, new in changes:
        assert old in prefix or old in fn
        prefix, fn = prefix.replace(old, new), fn.replace(old, new)
    file = "Art." + ext
    source = prefix + fn + suffix
    if view is None:
        view = Inspector({file: source})

    def pos(s):
        start = source.index(s, len(prefix))
        return dict(start=start, end=start + len(s))

    marker = "draw(z)" if ext in {"go", "py"} else "draw(z);"
    tickets = [pos("17"), pos("23")]
    obj = dict(tickets=tickets[::-1] if reverse else tickets, initial=0, allowed=[0],
               events=[dict(**pos(marker), next=[1, 0])], phase="exit")
    if mode is not None:
        obj["returns"] = mode
    return assess(view, file, len(prefix), len(prefix + fn), "alias_events", obj)["facts"]["alias_events"]


class TicketReturns(unittest.TestCase):
    def test_languages(self):
        for ext in ("java", "py", "js", "ts", "tsx", "ets", "go", "rs", "c", "cpp"):
            with self.subTest(ext=ext):
                result = query(ext)
                self.assertTrue(result["complete"], result["reasons"])
                self.assertEqual(result["states"], [[0, 1]])
                write = result["slots"][2]["writes"][0]
                self.assertEqual(write["sourceSlot"], 1)
                link = write["returnLink"]
                self.assertEqual(link["parameterIndex"], 1)
                self.assertEqual(link["argumentByteOffset"], write["read"]["byteOffset"])

    def unknown(self, ext, *changes):
        result = query(ext, changes)
        self.assertEqual(result["status"], "unknown", changes)
        for field in ("events", "slots", "witnesses", "tickets", "states", "pairs"):
            self.assertEqual(result[field], [])

    def test_legacy(self):
        self.assertEqual(query("js", mode=None)["reasons"], ["expected a simple local identifier"])
        self.assertEqual(query("rs", mode=None)["reasons"], ["unsupported Rust event syntax"])
        for mode in (True, 1, "parameter", []):
            with self.assertRaises(ValueError):
                query("js", mode=mode)
        local = [("pick(x,y)", "y")]
        self.assertEqual(query("js", local), query("js", local, mode=None))

    def test_branch_and_rebinding(self):
        changes = [("paint()", "paint(flag: boolean)"),
                   ("let z=pick(x,y);", "let z=x; if(flag){y=x;} z=pick(x,y); y=x;")]
        for reverse in (True, False):
            result = query("ts", changes, reverse=reverse)
            self.assertEqual(result["states"], [[0, 1], [1, 0]])
            self.assertEqual(result["reachedInputs"], 2)
            self.assertEqual(result["slots"][2]["writes"][1]["returnLink"]["parameterIndex"], 1)

    def test_unassigned_unused_argument(self):
        self.unknown("py", ("paint()", "paint(flag:bool)"), ("x=17", "if flag: x=17"))
        self.unknown("js", ("pick(x,y)", "pick(z,y)"))

    def test_shape(self):
        for replacement in ("b+0", "pick(a,b)", "a=b", "(b)", "a; return b"):
            self.unknown("js", ("return b", "return " + replacement))
        for actual in ("x+1,y", "x,missing", "...x,y", "x", "x,y,y", "x, y++"):
            self.unknown("js", ("pick(x,y)", "pick(" + actual + ")"))
        self.unknown("js", ("function pick", "pick=other; function pick"))
        self.unknown("js", ("let z", "let pick=x; let z"))
        self.unknown("ts", ("b:number", "b?:number"))
        self.unknown("py", ("a:int", "a:str"))
        self.unknown("go", ("b int", "b ...int"))
        self.unknown("java", ("static int", "int"))
        self.unknown("java", ("static int pick", "static int pick(int a){return a;} static int pick"))
        self.unknown("c", ("int pick", "#define hue 1\nint pick"))
        self.unknown("cpp", ("int a", "int &a"))
        self.unknown("rs", ("b:i32", "b:u32"))

    def test_limits(self):
        repeated = ("draw(z)", "z=pick(x,y); " * 15 + "draw(z)")
        self.assertTrue(query("js", [repeated])["complete"])
        self.unknown("js", ("draw(z)", "z=pick(x,y); " * 16 + "draw(z)"))
        over = query("js", [repeated, ("return b", "/*paint*/" * 550 + "return b")])
        self.assertEqual(over["reasons"], ["ticket return work limit exceeded"])
        self.assertEqual(over["slots"], [])
        eight = [("pick(a,b)", "pick(a,b,c,d,e,f,g,h)"), ("pick(x,y)", "pick(x,y,x,y,x,y,x,y)")]
        self.assertEqual(query("js", eight)["states"], [[0, 1]])
        self.unknown("js", ("pick(a,b)", "pick(a,b,c,d,e,f,g,h,i)"),
                     ("pick(x,y)", "pick(x,y,x,y,x,y,x,y,x)"))

    def test_order_independence(self):
        for ext in ("rs", "ts", "java"):
            expected = [query(ext, mode=None), query(ext)]
            for order in ((0, 1, 0), (1, 0, 1)):
                view = Inspector({"Art." + ext: "".join(example(ext))})
                for index in order:
                    mode = "parameters" if index else None
                    self.assertEqual(query(ext, mode=mode, view=view), expected[index])

    def test_reordered_calls(self):
        for ext in ("java", "ts", "rs"):
            changes = [("draw(z);", "z=pick(y,x); draw(z);")]
            if ext == "rs":
                changes.extend([("let z", "let mut z"), ("{b}", "{return b;}")])
            result = query(ext, changes)
            self.assertEqual(result["states"], [[1, 0]])
            writes = result["slots"][2]["writes"]
            self.assertEqual([row["sourceSlot"] for row in writes], [1, 0])
            self.assertNotEqual(writes[0]["returnLink"]["callByteOffset"],
                                writes[1]["returnLink"]["callByteOffset"])

    def test_exact_link(self):
        prefix, fn, _ = example("py")
        call = len(prefix) + fn.index("pick(x,y)")
        parameter = prefix.index("b:int")
        link = query("py")["slots"][2]["writes"][0]["returnLink"]
        self.assertEqual(link, dict(kind="parameter-argument", callerFile="Art.py", calleeFile="Art.py",
                                    parameterIndex=1, parameterByteOffset=dict(start=parameter, end=parameter+1),
                                    callByteOffset=dict(start=call, end=call+9),
                                    calleeByteOffset=dict(start=0, end=len(prefix)-1),
                                    argumentByteOffset=dict(start=call+7, end=call+8)))

    def test_invalid_source_and_line_break(self):
        broken = query("js", [("function pick", "; @ function pick")])
        self.assertFalse(broken["complete"])
        self.assertFalse(broken.get("slots"))
        self.unknown("js", ("return b", "return /*\n*/ b"))

    def test_modifier_uniqueness(self):
        for mods in ("private public static", "static static", "protected private static",
                     "final static final", "public static public"):
            self.unknown("java", ("static int pick", mods + " int pick"))
        for mods in ("private static final", "final public static", "protected static"):
            self.assertTrue(query("java", [("static int pick", mods + " int pick")])["complete"])

    def test_binding_names(self):
        self.unknown("py", ("a:int", "__debug__:int"))
        self.unknown("py", ("b:int", "__debug__:int"), ("return b", "return __debug__"))
        self.unknown("py", ("pick", "__debug__"))
        self.unknown("py", ("x", "__debug__"))
        for keyword in ("async", "await", "class", "True", "None", "for"):
            result = query("py", [("a:int", keyword + ":int")])
            self.assertFalse(result["complete"], keyword)
            self.assertFalse(result.get("slots"))
        self.assertTrue(query("py", [("a:int", "match:int")])["complete"])
        self.unknown("js", ("pick(a,b)", "pick(arguments,b)"))
        self.unknown("ts", ("a:number", "eval:number"))
        self.unknown("java", ("int a", "int _"))

    def test_reserved_scalar_bindings(self):
        for ext, formal, word in (
            ("c", "int a", "return"), ("cpp", "int a", "class"),
            ("java", "int a", "switch"), ("rs", "a:i32", "match"),
            ("go", "a,b int", "func"), ("py", "a:int", "for"),
            ("js", "a,b", "default"), ("ts", "a:number", "default"),
            ("tsx", "a:number", "default"), ("ets", "a:number", "default"),
        ):
            for old in (formal, "pick", "x"):
                with self.subTest(ext=ext, word=word, binding=old):
                    new = old.replace("a", word, 1) if old == formal else word
                    result = query(ext, [(old, new)])
                    # A parser rejection can occur before the protocol is built.
                    self.assertFalse(result["complete"])
                    self.assertFalse(result.get("slots"))
                    self.assertFalse(result.get("states"))
                    near = new.replace(word, word + "Tone")
                    self.assertEqual(query(ext, [(old, near)])["states"], [[0, 1]])

    def test_language_specific_scalar_bindings(self):
        for ext, old, new in (
            ("c", "int a", "int class"), ("cpp", "int a", "int final"),
            ("js", "a,b", "int,b"), ("ts", "a:number", "int:number"),
            ("rs", "a:i32", "union:i32"), ("go", "a,b int", "class,b int"),
        ):
            with self.subTest(ext=ext, name=new):
                self.assertEqual(query(ext, [(old, new)])["states"], [[0, 1]])

    def test_reserved_returned_parameter(self):
        self.unknown("cpp", ("int b", "int class"), ("return b", "return class"))
        self.unknown("ts", ("b:number", "default:number"), ("return b", "return default"))
