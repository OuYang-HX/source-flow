"""Typed inspection of static drawing exercises. Inputs are never run."""
import unittest
from unittest.mock import patch

from jstring import Inspector, Reason, Request
from jstring.decision_errors import Exhausted, is_strict


class Decisions(unittest.TestCase):
    def setUp(self):
        self.file = "brush.py"
        self.src = b"def draw(flag):\n    return not flag\n"
        self.start = self.src.index(b"not flag")
        self.end = self.start + 8
        self.view = Inspector({self.file: self.src, "bad.py": b"def (", "other.unknown": b"text",
                               "encoding.py": b"\xff", "number.py": b"7\n"})
        self.simple = Request("number.py", 0, 1, "syntax")
        self.contract = dict(inputs=[dict(name="flag", nullable=False)])
        self.formula = Request(self.file, self.start, self.end, "boolean_outcomes", self.contract)

    def test_mixed_batch(self):
        rows = [
            self.simple, self.formula, Request("bad.py", 0, 3, "value"),
            Request("other.unknown", 0, 2, "syntax"), Request("absent.py", 0, 1, "syntax"),
            Request(self.file, self.start, self.end-1, "syntax"), Request("encoding.py", 0, 1, "syntax"),
            Request(self.file, self.start, self.end, "boolean_outcomes", dict(inputs=[])),
            Request(self.file, self.start, self.end, "boolean_outcomes"),
            Request(self.file, self.start, self.end, "value", self.contract),
            Request(self.file, self.start, self.end, "boolean_outcomes",
                    dict(inputs=[dict(name="flag", nullable=True)])),
            Request(self.file, self.end-4, self.end, "value"), self.simple]
        results = self.view.decide_many(iter(rows))
        self.assertEqual([d.reason for d in results],
                         [Reason.SOLVED, Reason.SOLVED, Reason.INVALID_SOURCE, Reason.UNSUPPORTED,
                          Reason.INVALID_INPUT, Reason.INVALID_INPUT, Reason.INVALID_SOURCE,
                          Reason.INVALID_INPUT, Reason.INVALID_INPUT, Reason.INVALID_INPUT,
                          Reason.UNSUPPORTED, Reason.INDETERMINATE, Reason.SOLVED])
        self.assertEqual(results[1].answer, self.view.assess(self.file, self.start, self.end,
                         fact="boolean_outcomes", contract=self.contract))
        self.assertEqual(results[-2].answer, self.view.at(self.file, self.end-4, self.end, facts="value"))
        self.assertTrue(all(d.diagnostics for d in results[2:-2]))
        self.assertEqual(results, [self.view.decide(r) for r in rows])
        self.assertEqual(results, self.view.decide_many(reversed(rows))[::-1])
        self.assertFalse(is_strict())

    def test_legacy_exception_stays_a_value_error(self):
        invalid = dict(inputs=[dict(name=f"p{i}", nullable=False) for i in range(17)])
        with self.assertRaises(ValueError) as original:
            self.view.assess(self.file, self.start, self.end, fact="boolean_outcomes", contract=invalid)
        self.assertIs(type(original.exception), ValueError)
        request = Request(self.file, self.start, self.end, "boolean_outcomes", invalid)
        decision = self.view.decide(request)
        self.assertEqual((decision.reason, decision.diagnostics),
                         (Reason.INVALID_INPUT, (str(original.exception),)))
        self.assertEqual(self.view.decide(self.formula).reason, Reason.SOLVED)

    def test_detach_and_no_unsafe_contract_memo(self):
        with patch.object(self.view.evaluator, "exact_node", wraps=self.view.evaluator.exact_node) as resolve:
            a, b = self.view.decide_many([self.simple, self.simple])
            self.assertEqual(resolve.call_count, 1)
        a.answer["facts"]["syntax"]["reasons"].append("edited")
        a.answer["byteOffset"].clear()
        self.assertNotEqual(a, b)
        self.assertEqual(self.view.decide(self.simple), b)
        c, d = self.view.decide_many([self.formula, self.formula])
        c.answer["facts"]["boolean_outcomes"]["evidence"][0]["byteOffset"].clear()
        self.assertNotEqual(c, d)
        self.assertEqual(d, self.view.decide(self.formula))

    def test_unexpected_errors_are_not_diagnostics(self):
        for error in (ValueError("unexpected"), AssertionError("internal"), RuntimeError("defect")):
            with patch("jstring.boolean_outcomes.solve", side_effect=error):
                with self.assertRaises(type(error)) as got:
                    self.view.decide_many([self.simple, self.formula])
                self.assertIs(got.exception, error)
                self.assertFalse(is_strict())
        with patch("jstring.inspection.syntax", side_effect=ValueError("internal")):
            with self.assertRaisesRegex(ValueError, "internal"):
                self.view.decide(self.simple)
        with patch("jstring.inspection.syntax", side_effect=RecursionError):
            self.assertEqual(self.view.decide(self.simple).reason, Reason.EXHAUSTED)
        self.assertEqual(self.view.decide(self.simple).reason, Reason.SOLVED)

    def test_cost_is_limited(self):
        def batch():
            for _ in range(2049):
                self.assertFalse(is_strict())
                yield self.simple
            self.fail("read past limit")

        with patch.object(self.view, "_render") as render:
            with self.assertRaises(Exhausted):
                self.view.decide_many(batch())
            render.assert_not_called()

        def interrupted():
            yield self.simple
            raise RuntimeError("broken provider")

        with self.assertRaisesRegex(RuntimeError, "broken provider"):
            self.view.decide_many(interrupted())
        self.assertEqual(len(self.view.decide_many([self.simple] * 2048)), 2048)

    def test_malformed_records(self):
        for bad in (None, {}, Request(self.file, 0, True, "value"), Request(self.file, 1, 0, "value"),
                    Request([], 0, 2, "syntax"), Request("number.py", 0, 1, "full"),
                    Request("number.py", 0, 1, ["value"]), Request("number.py", 0, 1, "value", [])):
            self.assertEqual(self.view.decide(bad).reason, Reason.INVALID_INPUT)

    def test_real_unit_budget(self):
        self.view._unit.units.update(dict.fromkeys(range(2048)))
        self.assertEqual(self.view.decide(self.simple).reason, Reason.EXHAUSTED)

    def test_bounded_boolean_work(self):
        formula = b"(" * 80 + b"flag" + b")" * 80
        src = b"def draw(flag):\n    return " + formula
        start = src.index(b"(" * 80)
        view = Inspector({self.file: src})
        item = Request(self.file, start, len(src), "boolean_outcomes", self.contract)
        self.assertEqual(view.decide(item).reason, Reason.EXHAUSTED)
        self.assertFalse(view.assess(self.file, start, len(src), fact=item.fact,
                                     contract=item.contract)["facts"][item.fact]["complete"])

    def test_count_assumptions_and_boundaries(self):
        for file, src in [
            ("palette.py", b"def draw(warm: bool):\n    if warm:\n        dot()\n"),
            ("palette.c", b"#include <stdbool.h>\nvoid draw(bool warm){ if(warm){dot();} }\n"),
        ]:
            with self.subTest(file=file):
                view = Inspector({file: src})
                fn = view.evaluator.root_of(file).named_children[-1]
                pos = src.index(b"dot()")
                contract = dict(sites=[dict(start=pos, end=pos+5)], maximum=0)
                item = Request(file, *fn.byte_range, "call_totals", contract)
                ready = view.decide(item)
                self.assertEqual(ready.reason, Reason.SOLVED)
                fact = ready.answer["facts"]["call_totals"]
                self.assertEqual((fact["minCount"], fact["maxCount"], fact["comparison"]),
                                 ("0", "1", "crosses-limit"))
                self.assertTrue(any("bool" in x.lower() for x in fact["assumptions"]))
        src = b"def draw(warm):\n    while warm:\n        dot()\n"
        view = Inspector({self.file: src})
        pos = src.index(b"dot()")
        span = Request(self.file, pos, pos+5, "invocations")
        self.assertFalse(view.at(self.file, pos, pos+5, facts="invocations")["facts"]["invocations"]["complete"])
        self.assertEqual(view.decide(span).reason, Reason.UNSUPPORTED)

    def test_storage_contract(self):
        req = Request("number.py", 0, 1, "storage_values",
                      dict(write="sqlite-ordinary-insert", table="palette", columns={"x": "OTHER"}))
        self.assertEqual(self.view.decide(req).reason, Reason.INVALID_INPUT)

    def test_fault_in_storage_stays_visible(self):
        text = "INSERT INTO Tiles (Shade) VALUES (2);"
        first = text.index("2")
        view = Inspector({"a.sql": text})
        req = Request("a.sql", first, first+1, "storage_values",
                      dict(write="sqlite-ordinary-insert", table="tiles", columns={"Shade": "INTEGER"}))
        self.assertEqual(view.decide(req).reason, Reason.SOLVED)
        failure = ValueError("unexpected internal mapping failure")
        with patch("jstring.storage_values._mapping", side_effect=failure):
            with self.assertRaises(ValueError) as got:
                view.decide(req)
            self.assertIs(got.exception, failure)

    def test_sql_budget_is_visible_after_legacy_call(self):
        text = "SELECT width FROM canvas ORDER BY width;" + " " * 33000
        start = text.rindex("width")
        view = Inspector({"c.sql": text})
        req = Request("c.sql", start, start+5, "sql_projection")
        self.assertFalse(view.at("c.sql", start, start+5, facts=req.fact)["facts"][req.fact]["complete"])
        self.assertEqual(view.decide(req).reason, Reason.EXHAUSTED)

    def test_sql_partial_parse_and_output_copies(self):
        src = "SELECT 8 AS depth, 9 AS height GROUP BY 2, 1 ORDER BY height DESC NULLS LAST;"
        view = Inspector({"p.sql": src})
        start = src.rindex("height")
        req = Request("p.sql", start, start + 6, "sql_projection")
        self.assertEqual(view.evaluator.source_error("p.sql"), "sql parse error")
        with patch.object(view, "at", wraps=view.at) as ask:
            a, b = view.decide_many([req, req])
            self.assertEqual(ask.call_count, 1)
        self.assertEqual(a, b)
        self.assertEqual(a.reason, Reason.SOLVED)
        obj = a.to_dict()
        self.assertEqual(obj["reason"], "solved")
        obj["answer"]["scope"].append("edited")
        a.answer["facts"]["sql_projection"]["projection"].clear()
        self.assertNotEqual(a.answer["scope"], obj["answer"]["scope"])
        self.assertNotEqual(a, b)
        self.assertEqual(b, view.decide(req))

    def test_strict_budget_in_bulk_count(self):
        src = b"function draw(){dot();" + b"line();" * 65 + b"}\n"
        view = Inspector({"a.js": src})
        first = src.index(b"dot()")
        req = Request("a.js", 0, len(src) - 1, "call_totals",
                      dict(sites=[dict(start=first, end=first+5)], maximum=0))
        self.assertEqual(view.decide(req).reason, Reason.EXHAUSTED)
