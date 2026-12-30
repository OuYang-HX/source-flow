"""Static checks for explicitly anchored Java call chains and joint entry rows."""
from collections import Counter
from dataclasses import replace
import json
import unittest

from evaluation.quality import input_contexts as fixtures
from jstring import Inspector
from jstring.input_contexts import InputContextContract, describe
from jstring.structure import enclosing


def _prepare(case, view=None):
    data = case["contract"]
    view = Inspector(case["sources"]) if view is None else view.updated(case["sources"])
    node = view.evaluator.exact_node(**case["selection"])
    if not node:
        raise AssertionError("expected exact target")
    file = case["selection"]["file"]
    links = tuple((c["file"], view.evaluator.exact_node(**c)) for c in data["calls"])
    request = InputContextContract(file, node, links, tuple(map(tuple, data["inputs"])))
    args = view._ensure_flow(), file, node, view._unit(enclosing(node), "java")
    return view, args, request


def _read(case):
    _, args, request = _prepare(case)
    return describe(*args, contract=request)


def _simple(inputs=((3,),), expression="w + 1", argument="h", prefix="", suffix=""):
    body = ("static int frame(int h) { " + prefix + "return «0paint(" + argument + ")»" + suffix + "; }\n"
            "static int paint(int w) { return «x" + expression + "»; }")
    return fixtures._exercise("control", body, [(i, [], fixtures.OPEN) for i in inputs])


class InputContextTests(unittest.TestCase):
    def assertUnresolved(self, fact):
        self.assertFalse(fact["complete"])
        self.assertFalse(fact["selectedComplete"])
        self.assertIsNone(fact["allCallersCovered"])
        self.assertTrue(fact["reasons"])
        for row in fact["contexts"]:
            self.assertFalse(row["complete"])
            self.assertTrue(row["reasons"])
            self.assertIsNone(row.get("mayReach"))
            self.assertIsNone(row.get("value"))

    def test_prefix_and_suffix(self):
        self.assertUnresolved(_read(_simple(inputs=((0,),), prefix="int a = 2 / h; ")))
        self.assertUnresolved(_read(_simple(inputs=((None,),), prefix="int a = 8 % h; ", argument="2")))
        self.assertUnresolved(_read(_simple(inputs=((0,),), argument="4 / h")))
        for expr in (" + 7/h", " + Remote.width()"):
            answer = _read(_simple(inputs=((0,),), suffix=expr))
            self.assertTrue(answer["complete"], answer)
            self.assertEqual(answer["contexts"][0]["value"], 1)

    def test_old_snapshot_and_positions(self):
        one = _simple()
        old, args, request = _prepare(one)
        two = _simple(argument="h + 1")
        changed, current, selected = _prepare(two, old)
        self.assertIsNot(old, changed)
        self.assertEqual(describe(*current, contract=selected)["contexts"][0]["value"], 5)
        self.assertUnresolved(describe(*current, contract=request))
        self.assertUnresolved(describe(*current, contract=replace(selected, calls=request.calls)))
        self.assertUnresolved(describe(*args, contract=selected))
        self.assertUnresolved(describe(*args, contract=replace(request, file="Extra.java")))
        self.assertUnresolved(describe(*args, contract=replace(request, node=selected.node)))
        self.assertUnresolved(describe(*args[:3], current[3], contract=request))
        self.assertEqual(describe(*args, contract=request)["contexts"][0]["value"], 4)

    def test_malformed_and_excessive_inputs(self):
        _, args, req = _prepare(_simple())
        for inputs in (None, [[1]], (), ((1, 2),), ((False,),), (("2",),), ((1.0,),), ((2**53,),),
                       ((1,),)*33, ((1,)*9,), (([],),)):
            self.assertUnresolved(describe(*args, contract=replace(req, inputs=inputs)))
        for calls in ([], (), req.calls*5, ("abc",), ((False, req.node),),
                      ((req.file, None),), (("Absent.java", req.calls[0][1]),)):
            self.assertUnresolved(describe(*args, contract=replace(req, calls=calls)))
        self.assertUnresolved(describe(*args))
        self.assertUnresolved(describe(*args, contract={}))

    def test_detached_and_minimal(self):
        _, args, req = _prepare(_simple(argument="8", inputs=((22341,),)))
        before = describe(*args, contract=req)
        self.assertTrue(before["complete"])
        self.assertIsNone(before["allCallersCovered"])
        for secret in ("22341", "paint", "frame", "w + 1"):
            self.assertNotIn(secret, json.dumps(before))
            self.assertNotIn(secret, repr(req))
        before["calls"][0]["parameters"].clear()
        before["contexts"][0]["arguments"].clear()
        again = describe(*args, contract=req)
        self.assertEqual(again["contexts"][0]["arguments"], [[8]])
        self.assertEqual(len(again["calls"][0]["parameters"]), 1)

    def test_explicit_selection_never_closes_all_callers(self):
        case = next(row for row in fixtures.inventory()["rows"] if row["family"] == "paired-axes")
        answer = _read(case)
        self.assertTrue(answer["complete"])
        self.assertIsNone(answer["allCallersCovered"])
        self.assertEqual(answer["scope"], "selected-call-chain")
        self.assertEqual([s["value"] for s in answer["contexts"]], [10, 10, 0, 10, 0])
        self.assertEqual(len(answer["calls"]), 1)
        call = answer["calls"][0]
        def source(location):
            span = location["byteOffset"]
            text = case["sources"][location["file"]].encode()
            return text[span["start"]:span["end"]].decode()
        self.assertEqual(source(call), "Metrics.area(w, h)")
        self.assertTrue(source(call["caller"]).startswith("static int paint("))
        self.assertTrue(source(call["callee"]).startswith("static int area("))
        self.assertEqual([source(p["argument"]) for p in call["parameters"]], ["w", "h"])
        self.assertEqual([source(p["formal"]) for p in call["parameters"]], ["a", "b"])
        self.assertEqual([source(p) for p in answer["entryParameters"]], ["w", "h"])

    def test_mixed_rows_preserve_open_positions(self):
        answer = _read(_simple(inputs=((2,), (None,), (2,), (0,)), argument="18 / h"))
        self.assertFalse(answer["complete"])
        self.assertEqual([r["index"] for r in answer["contexts"]], [0, 1, 2, 3])
        self.assertEqual([r.get("value") for r in answer["contexts"]], [10, None, 10, None])
        self.assertEqual([r["mayReach"] for r in answer["contexts"]], [True, None, True, None])

    def test_unselected_callers_do_not_change_a_selected_chain(self):
        case = _simple()
        view, args, req = _prepare(case)
        first = describe(*args, contract=req)
        case["sources"]["Helper.java"] = "class Helper { static int also() { return Paper.paint(21); } }"
        _, other, req2 = _prepare(case, view)
        second = describe(*other, contract=req2)
        self.assertEqual(first, second)
        self.assertIsNone(second["allCallersCovered"])

    def test_too_deep_or_large(self):
        self.assertUnresolved(_read(_simple(expression="(" * 80 + "w" + ")" * 80)))
        self.assertUnresolved(_read(_simple(prefix="int i = 0;\n" + "i = i + 1;\n"*150)))

    def test_registered_traces(self):
        data = fixtures.inventory()
        counts = Counter()
        for case in data["rows"]:
            with self.subTest(family=case["family"]):
                result = _read(case)
                grades = fixtures._grade(case, result)
                self.assertEqual(grades, ["withheld" if l["state"] == fixtures.OPEN else l["state"]
                                          for l in case["labels"]])
                counts.update(grades)
        self.assertEqual(counts, {"exact": 104, "excluded": 9, "withheld": 42})

    def test_cross_file_pr_changes_only_one_argument(self):
        case = next(r for r in fixtures.inventory()["rows"] if r["family"] == "paired-axes")
        old, args, req = _prepare(case)
        original = describe(*args, contract=req)
        case["sources"]["Board.java"] = case["sources"]["Board.java"].replace("area(w, h)", "area(w, w)")
        changed, new_args, new_req = _prepare(case, old)
        self.assertUnresolved(describe(*new_args, contract=req))
        current = describe(*new_args, contract=new_req)
        self.assertEqual(current, _read(case))
        self.assertEqual([r.get("value") for r in current["contexts"]], [4, 25, 4, 4, 0])
        self.assertEqual(original, describe(*args, contract=req))
        absent = changed.updated({"Metrics.java": case["sources"]["Metrics.java"]})
        self.assertUnresolved(describe(absent._ensure_flow(), *new_args[1:], contract=new_req))

    def test_must_not_assume_invocation_narrowing(self):
        body = ("static int enter() { return «0width(2)»; }\n"
                "static int width(byte n) { return «xn»; }")
        self.assertUnresolved(_read(fixtures._exercise("conversion", body, [((), [], fixtures.OPEN)])))
        valid = body.replace("width(2)", "width((byte)2)")
        self.assertEqual(_read(fixtures._exercise("conversion", valid, [((), [], fixtures.OPEN)]))
                         ["contexts"][0]["value"], 2)

    def test_masked_shift_and_division(self):
        values = (-2147483648, -5, -1, 0, 3, 2147483647)
        for term, expected in (
            ("w / -1", lambda n: -n if n != -2147483648 else n),
            ("w >>> 31", lambda n: int(n < 0)),
            ("(short) w", lambda n: (n + 32768) % 65536 - 32768),
            ("(char) w", lambda n: n % 65536),
            ("(w << 33) ^ w", lambda n: ((n*2 ^ n) + 2**31) % 2**32 - 2**31),
        ):
            with self.subTest(term=term):
                result = _read(_simple(inputs=tuple((n,) for n in values), expression=term))
                self.assertTrue(result["complete"], result)
                self.assertEqual([r["value"] for r in result["contexts"]], [expected(n) for n in values])

    def test_joint_budget_does_not_discard_unanswered_rows(self):
        helpers = "".join(f"static int m{i}(int n) {{ return m{i+1}(n) + m{i+1}(n); }}\n"
                          for i in range(6))
        body = ("static int enter(int w) { return «0edge(m0(w))»; }\n"
                "static int edge(int n) { return «xn»; }\n" + helpers + "static int m6(int n) { return n; }")
        case = fixtures._exercise("budget", body, [((i,), [], fixtures.OPEN) for i in range(32)])
        result = _read(case)
        self.assertFalse(result["complete"])
        self.assertEqual(len(result["contexts"]), 32)
        self.assertTrue(any("limit" in s for s in result["reasons"]))
        for i, row in enumerate(result["contexts"]):
            if row["complete"]:
                self.assertEqual(row["value"], 64*i)
            else:
                self.assertIsNone(row["mayReach"])
                self.assertNotIn("value", row)
        self.assertEqual(_read(case), result)

    def test_four_calls_and_eight_parameters(self):
        parameters = ",".join("int v" + str(i) for i in range(8))
        arguments = ",".join("v" + str(i) for i in reversed(range(8)))
        chain = "".join(f"static int s{i}({parameters}) {{ return «{i}s{i+1}({arguments})»; }}\n"
                        for i in range(4))
        chain += f"static int s4({parameters}) {{ return «xv7 - v0»; }}"
        case = fixtures._exercise("shape", chain, [(tuple(range(i, i+8)), [], fixtures.OPEN) for i in range(32)])
        result = _read(case)
        self.assertTrue(result["complete"], result["reasons"])
        self.assertEqual(len(result["entryParameters"]), 8)
        for i, row in enumerate(result["contexts"]):
            start = list(range(i, i+8))
            self.assertEqual(row["arguments"], [start[::-1], start]*2)
            self.assertEqual(row["value"], 7)


    def test_selected_expression_under_void_callers(self):
        source = ("static void run(int h) { if (h > 0) «0draw(h + 2)»; }\n"
                  "static void draw(int n) { int pen = «xn / 2»; }")
        case = fixtures._exercise("void", source, [((4,), [(6,)], 3), ((0,), [], fixtures.SKIP)])
        result = _read(case)
        self.assertEqual(fixtures._grade(case, result), ["exact", "excluded"])

    def test_constant_and_member_name_are_distinct(self):
        source = ("static final int INSET = 8; static int enter() { return «0fit()»; }\n"
                  "static int fit() { return «xINSET» + 1; }")
        case = fixtures._exercise("constant", source, [((), [()], 8)])
        self.assertEqual(fixtures._grade(case, _read(case)), ["exact"])
        member = ("static final int inner = 2; static int enter() { return «0fit()»; }\n"
                  "static int inner() { return 7; }\n"
                  "static int fit() { return «xinner»(); }")
        case = fixtures._exercise("member", member, [((), [], fixtures.OPEN)])
        self.assertUnresolved(_read(case))

    def test_receivers_and_unconfirmed_prior_evaluations(self):
        cases = (
            ("static int run() { return «0pixel(3)»; }", "int pixel(int n) { return «xn»; }"),
            ("static int run() { return «0Outside.pixel(3)»; }", "static int pixel(int n) { return «xn»; }"),
            ("static int run() { return «0pixel(7)»; }", "static int pixel(int n) { return «xn»; }",
             "static int pixel(int n) { return n + 1; }"),
            ("static int run() { return «0pixel(3)»; }",
             "static int pixel(int n) { int unused = Other.read(); return «xn»; }"),
            ("static int run() { return «0pixel(3)»; }",
             "static int pixel(int n) { Object o = new Object(); Paper x = (Paper)o; return «xn»; }"),
        )
        for members in cases:
            with self.subTest(members=members):
                row = fixtures._exercise("protection", "\n".join(members), [((), [], fixtures.OPEN)])
                self.assertUnresolved(_read(row))


if __name__ == "__main__":
    unittest.main()
