"""Public query checks on small, inert drawings. Never load the source as code."""
import json
import unittest

from jstring import Inspector


def inputs(*names, nullable=()):
    return {"inputs": [{"name": name, "nullable": name in nullable} for name in names]}


def question(file, source, expr, contract):
    start = source.encode().rindex(expr.encode())
    last = start + len(expr.encode())
    view = Inspector({file: source})
    return view.assess(file, start, last, fact="boolean_outcomes", contract=contract)["facts"]["boolean_outcomes"]


class BooleanOutcomes(unittest.TestCase):
    def assert_unknown(self, answer):
        self.assertFalse(answer["complete"])
        self.assertTrue(answer["reasons"])
        self.assertEqual(answer["verdict"], "unknown")
        for k in ("counts", "witnesses", "essential"):
            self.assertIsNone(answer[k])
        self.assertFalse(answer["evidence"])

    def test_names_are_only_in_contract(self):
        source = "// 画\r\nfunction paint(amber, violet) {return amber && !amber || violet;}"
        file = "color.js"
        start = source.encode().index(b"amber &&")
        last = source.encode().index(b";")
        view = Inspector({file: source})
        schema = inputs("amber", "violet")

        def ask():
            return view.assess(file, start, last, fact="boolean_outcomes", contract=schema)["facts"]["boolean_outcomes"]
        self.assert_unknown(view.at(file, start, last, facts="boolean_outcomes")["facts"]["boolean_outcomes"])
        fact = ask()
        self.assertTrue(fact["complete"])
        self.assertEqual(fact["counts"], {"true": 2, "false": 2, "null": 0})
        self.assertEqual(fact["witnesses"], {"true": [False, True], "false": [False, False], "null": None})
        self.assertEqual(fact["essential"], [1])
        self.assertEqual([ev["index"] for ev in fact["evidence"]], [0, 1, 0, 0, 1])
        for ev in fact["evidence"]:
            self.assertEqual((ev["file"], ev["line"]), (file, 2))
            span = ev["byteOffset"]
            value = source.encode()[span["start"]:span["end"]]
            self.assertEqual(value, (b"amber", b"violet")[ev["index"]])
        self.assertNotIn("violet", json.dumps(fact))
        fact["evidence"].clear()
        fact["witnesses"]["true"][1] = None
        self.assertEqual(ask()["witnesses"]["true"], [False, True])
        self.assertEqual(len(ask()["evidence"]), 5)
        self.assert_unknown(view.assess(file, start+1, last, fact="boolean_outcomes",
                                        contract=schema)["facts"]["boolean_outcomes"])

    def test_constant_and_influence(self):
        expr = "p || !p"
        for suffix, template in [
            ("java", "class Dot { static boolean dark(boolean p) { return %s; } }"),
            ("rs", "fn dark(p:bool)->bool { %s }"),
            ("ts", "function dark(p:boolean) { if (%s) return 1; return 2; }"),
            ("tsx", "function dark(p:boolean) { return %s; }"),
            ("ets", "function dark(p:boolean):boolean { return %s; }"),
            ("cpp", "bool dark(bool p) { return %s; }"),
            ("c", "_Bool dark(_Bool p) { return %s; }"),
            ("go", "package ink\nfunc dark(p bool) bool { return %s }"),
        ]:
            with self.subTest(suffix=suffix):
                result = question("ink."+suffix, template % expr, expr, inputs("p"))
                self.assertEqual(result["verdict"], "always-true", result)
                self.assertEqual(result["essential"], [])
                self.assertEqual(result["counts"]["true"], 2)
        result = question("a.py", "def draw(p,q):\n return p and not p", "p and not p", inputs("p", "q"))
        self.assertEqual(result["verdict"], "always-false")
        self.assertEqual(result["counts"]["false"], 4)
        self.assertEqual(result["essential"], [])

    def test_sql_unknown_is_an_outcome(self):
        expr = "p OR NOT p"
        stmt = "SELECT ink FROM dots WHERE " + expr
        binary = question("dots.sql", stmt, expr, inputs("p"))
        self.assertEqual(binary["verdict"], "always-true")
        schema = inputs("p", nullable=["p"])
        ternary = question("dots.sql", stmt, expr, schema)
        self.assertEqual(ternary["verdict"], "mixed")
        self.assertEqual(ternary["witnesses"], {"true": [False], "false": None, "null": [None]})
        self.assertEqual(ternary["essential"], [0])
        self.assertEqual([e["role"] for e in ternary["evidence"]], ["column", "column"])
        result = question("dots.sql", "SELECT p = NULL FROM dots", "p = NULL", schema)
        self.assertTrue(result["complete"])
        self.assertEqual(result["verdict"], "always-null")
        self.assertEqual(result["counts"]["null"], 3)
        self.assertEqual(result["essential"], [])
        expr = "p IS UNKNOWN"
        checked = question("dots.sql", "SELECT "+expr+" FROM dots", expr, schema)
        self.assertEqual(checked["counts"], {"true": 1, "false": 2, "null": 0})
        self.assertEqual(checked["witnesses"]["true"], [None])

    def test_exact_domain_limits(self):
        names = ["p"+str(i) for i in range(16)]
        expr = "p0 AND p15"
        term = expr + " AND " + " AND ".join(names[1:15])
        source = "SELECT " + term + " FROM dots"
        result = question("dots.sql", source, term, inputs(*names))
        self.assertEqual(result["counts"], {"true": 1, "false": 65535, "null": 0})
        self.assertEqual(result["essential"], list(range(16)))
        self.assert_unknown(question("dots.sql", source, term, inputs(*names, nullable=names[:1])))

    def test_schema_and_incomplete_inputs(self):
        file, source = "x.py", "def paint(ink): return not ink"
        for schema in (None, {}, inputs(), inputs("a", "a"), inputs("ink "+ "x"),
                       {"inputs": [{"name": "ink", "nullable": 1}]},
                       {"inputs": [{"name": "ink"}]}, {**inputs("ink"), "extra": 0},
                       inputs(*("n"+str(i) for i in range(17)))):
            with self.subTest(schema=schema), self.assertRaises(ValueError):
                question(file, source, "not ink", schema)
        for expr, schema in (("ink", inputs("ink")), ("not ink", inputs("other")),
                             ("not ink", inputs("ink", nullable={"ink"}))):
            self.assert_unknown(question(file, source, expr, schema))
        for ext, code, expr in [
            ("js", "function f(a) { return a || pick(); }", "a || pick()"),
            ("rs", "fn f(a:bool)->bool { !a; }", "!a"),
            ("sql", "SELECT a OR b FROM colors", "a OR b"),
            ("sql", "SELECT a FROM x JOIN y ON a=b", "a"),
            ("go", "package ink\nfunc f(a int) bool {return a == a}", "a == a"),
        ]:
            self.assert_unknown(question("ink."+ext, code, expr, inputs("a")))
