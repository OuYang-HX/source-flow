"""Exact finite inputs and conservative language boundaries for source predicates."""
import unittest

from evaluation.quality import predicate_table as protocol
from jstring.inspection import Inspector
from jstring.predicate_table import PredicateContract, describe
from jstring.structure import units


def _context(file, source):
    view = Inspector({file: source})
    node, = units(view.evaluator.root_of(file))
    return view._ensure_flow(), file, node, view._unit(node, view.evaluator.language_of(file))


def _ask(ext, source, intervals=((-1, 1),)):
    args = _context("Page." + ext, source)
    return describe(*args, contract=PredicateContract(args[1], args[2], intervals))


class PredicateTableTest(unittest.TestCase):
    def assertUnknown(self, row):
        self.assertFalse(row["complete"])
        self.assertEqual((row["status"], row["verdict"]), ("unknown", "unknown"))
        self.assertEqual(row["parameters"], [])
        self.assertTrue(row["reasons"])
        for key in ("counts", "inputs", "trueBits", "falseBits", "trueWitness", "falseWitness"):
            self.assertIsNone(row[key])

    def test_registered_denominators(self):
        data = protocol.register()
        self.assertEqual(data["inventory"]["cases"], 358)
        self.assertEqual(data["inventory"]["verdicts"], {
            "mixed": 131, "always-true": 49, "always-false": 29, "unknown": 149})
        self.assertEqual((data["inventory"]["points"], data["inventory"]["positive"]), (7412, 3715))
        # Exercise the registered scorer without putting the full replay in CI.
        sample = [q for q in data["queries"] if q["id"].split("/")[1] in ("mirror", "overflow", "choice")]
        subset = dict(data, queries=sample)
        first = protocol.replay(subset, "typed")
        self.assertEqual(first["counts"], dict(exact=20, protected=10, coveredPoints=250))
        self.assertEqual(first, protocol.replay(subset, "typed", reverse=True))

    def test_cross_language_coordinate_order(self):
        sources = {
            "java": "class Page { static boolean fits(int a, int b) {return a<=b && b!=0;} }",
            "go": "package marks;func fits(a,b int) bool {return a<=b && b!=0;}",
            "rs": "fn fits(a:i32,b:i32)->bool { a <= b && b!=0 }",
            "c": "int fits(const int a, int b) {return a<=b && b!=0;}",
            "cpp": "bool fits(int a, int b) {return a<=b && b!=0;}",
            "py": "def fits(a,b): return a<=b and b!=0",
            "js": "function fits(a,b) { return a<=b && b!==0; }",
            **{s: "function fits(a:number,b:number):boolean{return a<=b && b!==0;}"
               for s in ("ts", "tsx", "ets")},
        }
        for ext, source in sources.items():
            with self.subTest(ext=ext):
                row = _ask(ext, source, ((-1, 1), (-1, 1)))
                self.assertEqual(row["trueBits"], "101001001", row)
                self.assertEqual(row["falseBits"], "010110110")
                self.assertEqual(row["counts"], {"true": 4, "false": 5})
                self.assertEqual((row["trueWitness"], row["falseWitness"]), ([-1, -1], [-1, 0]))
                self.assertEqual(row["inputs"], 9)

    def test_boolean_codes_and_exact_utf8_declarations(self):
        source = "# 地图\ndef fits(visible: bool, gap: int) -> bool:\n    return gap > 0 if visible else gap < 0\n"
        row = _ask("py", source, ((0, 1), (-1, 1)))
        self.assertEqual(row["trueBits"], "100001")
        self.assertEqual(row["trueWitness"], [0, -1])
        self.assertTrue(any("false as 0" in s and "true as 1" in s for s in row["assumptions"]))
        self.assertEqual([p["sort"] for p in row["parameters"]], ["boolean", "integer"])
        for param, name in zip(row["parameters"], ("visible", "gap"), strict=True):
            location = param["declaration"]
            span = location["byteOffset"]
            self.assertEqual(location["line"], 2)
            self.assertEqual(source.encode()[span["start"]:span["end"]], name.encode())
        for invalid in (((0, 2), (0, 0)), ((-1, 0), (0, 1)), ((False, True), (0, 1))):
            self.assertUnknown(_ask("py", source, invalid))

    def test_contract_bound_to_file_selection_snapshot_and_unit(self):
        source = "def right(a): return a > 0"
        args = _context("Page.py", source)
        other = _context("Page.py", source)
        valid = ((0, 1),)
        self.assertUnknown(describe(*args))
        for contract in (PredicateContract("Map.py", args[2], valid),
                         PredicateContract("Page.py", other[2], valid),
                         PredicateContract("Page.py", args[2].child_by_field_name("name"), valid)):
            self.assertUnknown(describe(*args, contract=contract))
        contract = PredicateContract("Page.py", args[2], valid)
        self.assertUnknown(describe(*args[:3], other[3], contract=contract))
        self.assertUnknown(describe(other[0], *args[1:], contract=contract))
        self.assertUnknown(describe(*args[:2], None, args[3], contract=contract))
        self.assertEqual(describe(*args, contract=contract)["trueBits"], "01")

    def test_no_partial_holdovers_or_aliasing_between_contracts(self):
        args = _context("Page.py", "def right(a): return a > 0")
        def query(domain):
            return describe(*args, contract=PredicateContract("Page.py", args[2], domain))

        row = query(((-128, 127),))
        self.assertEqual(row["trueBits"], "0" * 129 + "1" * 127)
        row["parameters"][0]["interval"][0] = 0
        row["trueWitness"].clear()
        for bad in ((), ((0, 256),), [(0, 1)], ([0, 1],), ((0, 1, 2),), ((0, 1.0),),
                    ((0, True),), ((0, 0), (0, 0)), ((2, 1),), ((0, 1 << 80),)):
            self.assertUnknown(query(bad))
        self.assertEqual(query(((-5, -3),))["verdict"], "always-false")
        self.assertIsNone(query(((1, 1),))["falseWitness"])
        fresh = query(((-128, 127),))
        self.assertEqual(fresh["parameters"][0]["interval"], [-128, 127])
        self.assertEqual(fresh["trueWitness"], [1])

    def test_no_implicit_truthy_return(self):
        self.assertEqual(_ask("c", "int mark(int a) {return a && a<0;}")["trueBits"], "100")
        self.assertEqual(_ask("cpp", "bool mark(int a) {return !a;}")["trueBits"], "010")
        for ext, source in [
            ("java", "class Page {static boolean mark(int a){return !a;}}"),
            ("c", "int mark(int a){return a;}"),
            ("js", "function mark(a){return a && a<0;}"),
            ("ts", "function mark(a:number):boolean{return !a;}"),
            ("py", "def mark(a): return a and a<0"),
            ("rs", "fn mark(a:i32)->bool { !a }"),
            ("go", "package marks\nfunc mark(a int) bool {return !a}"),
        ]:
            self.assertUnknown(_ask(ext, source))

    def test_short_circuit_and_demanded_overflow(self):
        hi = 2147483647
        for ext, source in [
            ("py", "def mark(width): return width < 1 < width + 1"),
            ("js", "function mark(width){return width<1 ? width+1>0 : false;}"),
            ("rs", "fn mark(width:i32)->bool { if width<1 {width+1>0} else {false} }"),
        ]:
            self.assertEqual(_ask(ext, source, ((hi, hi),))["trueBits"], "0")
        self.assertUnknown(_ask("cpp", "bool mark(int width){return width*width>0;}", ((181, 182),)))
        self.assertUnknown(_ask("py", "def mark(width): return width == width or (2147483647 + 1 > 0)"))
        self.assertUnknown(_ask("py", "def mark(width): return width == width or margin > 0"))
        self.assertUnknown(_ask("js", "function mark(width){return true || mark(width);}"))

    def test_no_ambiguous_bindings(self):
        for variant in ("None", "Some", "Ok", "Err"):
            self.assertUnknown(_ask("rs", f"fn small({variant}:i32)->bool {{{variant} < 2}}"))
        self.assertEqual(_ask("rs", "fn small(n:i32)->bool {n-2 < 0}")["trueBits"], "111")
        self.assertUnknown(_ask("go", "package _\nfunc small(n int) bool {return n < 2}"))
        self.assertUnknown(_ask("go", "package shapes\nfunc small(true int) bool {return true < 2}"))
        self.assertUnknown(_ask("go", "package shapes\nfunc small(n int) bool {return n < 2;;}"))
        self.assertUnknown(_ask("c", "#define ROUND 1\nint small(int n) {return n < 2;}"))
        self.assertUnknown(_ask("java", "class Page {boolean small(int n){return n < 2;}}"))

    def test_only_one_direct_return(self):
        for ext, source in [
            ("js", "function mark(a){return /*\n*/ a < 1;}"),
            ("ts", "function mark(a:number):number{return a<1;}"),
            ("rs", "fn mark(a:i32)->bool { if a > 0 {true} else {false}; }"),
            ("py", "def mark(a):\n    if a: return True\n    return False\n"),
            ("py", "def mark(a): return [a][0] < 1"),
            ("py", "def mark(a,b,c,d,e): return a < 1"),
            ("py", "def mark(): return True"),
            ("js", "function mark(a){return a<1;} function scale(a){return a>1;}"),
        ]:
            with self.subTest(ext=ext, source=source):
                file = "Page." + ext
                view = Inspector({file: source})
                node = next(units(view.evaluator.root_of(file)))
                args = view._ensure_flow(), file, node, view._unit(node, view.evaluator.language_of(file))
                self.assertUnknown(describe(*args, contract=PredicateContract(file, node, ((0, 1),))))

    def test_bounded_work_on_correlated_large_axes(self):
        result = _ask("py", "def mark(a): return a + a < 0", ((-128, 127),))
        self.assertEqual(result["trueBits"], "1" * 128 + "0" * 128)
        clause = "(a == a)"
        for _ in range(6):
            clause = f"({clause} and {clause})"
        result = _ask("py", "def mark(a): return " + clause, ((-128, 127),))
        self.assertUnknown(result)
        self.assertTrue(any("limit" in s for s in result["reasons"]))


if __name__ == "__main__":
    unittest.main()
