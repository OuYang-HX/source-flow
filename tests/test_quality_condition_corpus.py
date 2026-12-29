"""Offline, synthetic tests for ESLint fixture extraction and evidence accounting."""
import json
import unittest

from evaluation.quality.condition_corpus import FACTS, PREFIX, classify, evaluate, inventory


def suite(valid=(), invalid=()):
    codes = ", ".join(json.dumps(s, ensure_ascii=False) for s in valid)
    errors = ", ".join("{code:" + json.dumps(s) + ', errors:[{messageId:"unexpected"}]}'
                       for s in invalid)
    return ('ruleTester.run("no-constant-condition", rule, {valid:[' + codes
            + "], invalid:[" + errors + "]});").encode()


def answer(fact, **details):
    offset = dict(start=3, end=7)
    data = dict(complete=True, reasons=[], assumptions=[], byteOffset=dict(offset))
    data.update(details)
    return dict(byteOffset=offset, facts={fact: data})


class ConditionCorpusTests(unittest.TestCase):
    def test_inventory_retains_all_slots_and_ambiguous_labels(self):
        data, sources = inventory(suite(
            valid=["const gap = 2", "for(;;);", "if (123);", "if (123);", "if ( ) {}"],
            invalid=["while (true) { if (true) {} }", "if (123);", "0 ? 1 : 2;"]))
        self.assertEqual(len(sources), data["counts"]["cases"])
        self.assertEqual(data["counts"]["noSlot"], 1)
        self.assertEqual(data["counts"]["syntaxErrors"], 1)
        self.assertEqual(data["counts"]["omitted"], 1)
        self.assertEqual(data["counts"]["oppositeGroups"], 1)
        self.assertEqual(data["counts"]["diagnosticsWithoutCoordinates"], 3)
        self.assertEqual(data["slots"], dict(ternary=1, **{"if": 4, "for": 1, "while": 1}))
        self.assertEqual(data["labels"]["if/ambiguous-warning"], 1)
        self.assertEqual(data["labels"]["if/single-warning"], 1)
        self.assertEqual(data["counts"]["wrapped"], 3)
        self.assertEqual(data["counts"]["explicit"], 6)
        self.assertEqual(data["cases"][3]["index"], 4)

    def test_wrapper_requires_closed_single_empty_branch_and_exact_utf8_bytes(self):
        data, codes = inventory(suite(valid=["/*栏*/ if ((2 < 4)) {}", "if (4n) {}",
                                              "if (true) { 3; }", "if (label) {}",
                                              "function show(){ if(true) {} }"]))
        case = data["cases"][0]
        span = case["sites"][0]["span"]
        self.assertEqual(codes[0][slice(*span)], b"(2 < 4)")
        self.assertEqual(case["wrapped"]["span"], [n + len(PREFIX) for n in span])
        self.assertEqual(data["counts"]["wrapped"], 1)

    def test_external_and_bound_names_and_rule_options(self):
        fixture = suite(valid=["function draw(gap) { if (gap + margin) {} }",
                               "if (Boolean(1)) {}", "for (let x = 0; x < 1; x++) {}"])
        fixture = fixture.replace(b'"if (Boolean(1)) {}"',
                                  b'{code:"if (Boolean(1)) {}", languageOptions:'
                                  b'{globals:{Boolean:"off"}}}')
        data, _ = inventory(fixture)
        first, second, third = [case["sites"][0] for case in data["cases"]]
        self.assertEqual((first["local"], first["external"]), (["gap"], ["margin"]))
        self.assertEqual(second["external"], ["Boolean"])
        self.assertEqual(third["local"], ["x"])
        with self.assertRaises(ValueError):
            inventory(fixture.replace(b'"if (Boolean(1)) {}"', b"makeSource()"))

    def test_projections_are_independent_and_reason_free(self):
        def verdict(fact, **details):
            return classify(answer(fact, **details), fact, (3, 7))

        for kind, value, expected in (("boolean", False, "always-false"),
                                      ("integer", -2, "always-true"),
                                      ("string", "", "always-false"), ("null", None, "always-false"),
                                      ("finite", [0, 1], "unknown"), ("integer", True, "unknown")):
            self.assertEqual(verdict("state", kind=kind, value=value), expected)
        self.assertEqual(verdict("state", kind="null"), "unknown")
        self.assertEqual(verdict("relations", mayReach=True), "unknown")
        self.assertEqual(verdict("relations", mayReach=False), "unreachable")
        self.assertEqual(verdict("guards", verdict="mixed"), "mixed")
        self.assertEqual(verdict("guards", verdict="mixed", assumptions=["boolean"]), "conditional")
        self.assertEqual(verdict("guards", verdict="always-true", reasons=["partial"]), "unknown")
        self.assertEqual(verdict("guards", verdict="always-false", complete=False), "unknown")
        self.assertEqual(verdict("guards", verdict="always-true", byteOffset={}), "misaligned")
        self.assertEqual(classify(answer("state"), "state", (4, 7)), "misaligned")

    def test_errors_do_not_drop_other_queries(self):
        class Stub:
            def __init__(self, files):
                self.source = files["Page.js"]

            def at(self, name, start, end, facts):
                if self.source.startswith("if"):
                    raise ValueError("no evidence")
                return answer(facts, verdict="always-true")

        report = evaluate(*inventory(suite(invalid=["if(true);"])), Stub)
        for fact in FACTS:
            self.assertEqual([r["status"] for r in report["results"][fact]["rows"]],
                             ["error", "misaligned"])


if __name__ == "__main__":
    unittest.main()
