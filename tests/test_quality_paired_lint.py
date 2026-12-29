"""Only mock public responses and hand-written syntax. No engine or external tests."""
from collections import Counter
from copy import deepcopy
import unittest

from evaluation.quality import paired_lint as pair


def location(a, b):
    return dict(line=1, byteOffset=dict(start=a, end=b))


def response(lang, fact, start, end, **data):
    file, language = {"python": ("Item.py", "python"), "go": ("item.go", "go"),
                      "eslint": ("Page.js", "javascript")}[lang]
    return dict(file=file, language=language, **location(start, end), facts={fact: data})


def old_single(lang, site):
    manifest = dict(corpus=lang, language=lang, old="mock", baseline="demo",
                    file="item.go" if lang == "go" else "Item.py", sites=[site],
                    fact="shift_operands" if lang == "go" else "truth")
    old = {}
    for fact in pair.lint.FACTS[lang]:
        result = response(lang, fact, *site["span"], complete=False, reasons=["mock"])
        old[fact] = [dict(span=site["span"], result=result)]
    return manifest, dict(manifest="mock", predictions={v: deepcopy(old) for v in pair.VERSIONS})


def run_with(manifest, answers):
    rows = [dict(index=i, span=site["span"], answer=a)
            for i, (site, a) in enumerate(zip(manifest["sites"], answers, strict=True))]
    return dict(manifest=pair._digest(pair.encode(manifest)),
                predictions={v: deepcopy(rows) for v in pair.VERSIONS})


def script():
    data = b'''ruleTester.run("no-constant-condition", rule, {
        valid: ["if (color) {}", "for (;;) {}", "const number = 8;", "if (color) {}"],
        invalid: [
            {code: "if (3 < 4) {}", errors: [{messageId: "unexpected"}]},
            {code: "if (color) {} while (false) {}", errors: [{messageId: "unexpected"}]}
        ]
    });'''
    manifest, sources = pair._eslint(data)
    manifest.update(corpus="eslint", fact="truth", baseline="demo")
    rows = [dict(status="unknown", **{k: s[k] for k in pair.ES_KEYS}) for s in manifest["sites"]]
    old = dict(inventorySha256=manifest["old"], results={f: dict(rows=deepcopy(rows)) for f in pair.ecma.FACTS})
    return manifest, sources, old


class PairedLint(unittest.TestCase):
    def setUp(self):
        site = dict(form="compound", span=[0, 10], line=1, token=[2, 5], operator="<<=",
                    node="assignment_statement", label=dict(rule="shift", width=8, count=10))
        self.go, self.prior = old_single("go", site)
        self.answer = response("go", "shift_operands", 0, 10, operator="<<=", complete=True, reasons=[],
                               operand=dict(bits=8), count=dict(values=[10]), atLeastWidth="all",
                               negative="none", behavior=dict(atLeastWidth="defined"),
                               evidence=[dict(role="operator", file="item.go", **location(2, 5))])

    def go_row(self):
        report = pair.score(self.go, self.prior, run_with(self.go, [self.answer]))
        return report["results"]["original"]["rows"][0]

    def test_compound_preserves_symbol_token_and_numeric_contract(self):
        self.assertEqual(self.go_row()["current"]["numeric"], "exact")
        self.assertEqual(self.go_row()["changes"]["shifts"], "additional-wide")
        data = self.answer["facts"]["shift_operands"]
        data["count"]["values"] = [11]
        self.assertEqual(self.go_row()["current"]["numeric"], "different")
        data["operator"] = "<<"
        self.assertEqual(self.go_row()["current"]["status"], "misplaced")
        data["operator"] = "<<="
        data["evidence"][0]["byteOffset"]["end"] -= 1
        self.assertEqual(self.go_row()["changes"]["shifts"], "failed")

    def test_conditional_numeric_separate_from_unqualified(self):
        self.answer["facts"]["shift_operands"]["assumptions"] = ["declared context"]
        row = self.go_row()
        self.assertEqual(pair._column(row["current"], "numeric"), "conditional-other/exact")
        self.assertEqual(row["changes"]["shifts"], "conditional-only")

    def test_truth_requires_offsets_and_reasons(self):
        site = dict(span=[5, 9], line=1, form="if_statement", node="identifier")
        manifest, old = old_single("python", site)
        answer = response("python", "truth", 5, 9, complete=False, verdict="unknown", reasons=["open"],
                          assumptions=[], **location(5, 9))

        def status():
            report = pair.score(manifest, old, run_with(manifest, [answer]))
            return report["results"]["original"]["rows"][0]["current"]["status"]

        self.assertEqual(status(), "unknown")
        data = answer["facts"]["truth"]
        data["reasons"] = []
        self.assertEqual(status(), "invalid")
        data["byteOffset"]["start"] += 1
        self.assertEqual(status(), "misplaced")
        data["byteOffset"]["start"] -= 1
        answer["byteOffset"]["end"] += 1
        self.assertEqual(status(), "misplaced")

    def test_function_summary_and_assumed_direction(self):
        site = dict(span=[5, 14], line=1, form="if_statement", node="lambda")
        manifest, old = old_single("python", site)
        for v in pair.VERSIONS:
            old["predictions"][v]["state"][0]["result"]["facts"]["state"].update(
                complete=True, reasons=[], kind="integer", value=0)
        answer = response("python", "truth", 5, 14, complete=True, reasons=[], verdict="always-true",
                          assumptions=[], **location(5, 14))
        run = run_with(manifest, [answer])
        run["predictions"]["masked"][0]["answer"]["facts"]["truth"]["assumptions"] = ["normal evaluation"]
        report = pair.score(manifest, old, run)
        original = report["results"]["original"]["rows"][0]
        self.assertEqual(original["changes"], {"guards": "additional-always-true", "state": "function-summary"})
        self.assertEqual(original["old"]["state"], "falsy")
        control = report["results"]["masked"]["rows"][0]
        self.assertEqual(pair._column(control["current"]), "conditional-normal/always-true")
        self.assertEqual(report["controlChanges"], {"answers": [0], "projection": [0]})

    def test_rule_tester_cases_slots_ambiguity_and_wrappers(self):
        manifest, sources, old = script()
        answers = [response("eslint", "truth", *site["span"], complete=True, reasons=[],
                            verdict="always-true", assumptions=[], **location(*site["span"]))
                   for site in manifest["sites"]]
        self.assertEqual(sources["masked"], sources["original"])
        report = pair.score(manifest, old, run_with(manifest, answers))["results"]["original"]
        self.assertEqual(len(report["cases"]), 6)
        self.assertEqual(sum(s["slots"] for s in report["cases"]), 6)
        self.assertEqual(Counter(r["status"] for r in report["cases"]),
                         dict(proved=4, omitted=1, **{"no-slot": 1}))
        self.assertEqual(len(report["cases"][-1]["queries"]), 2)
        self.assertEqual(report["cases"][-1]["label"], "ambiguous-warning")
        self.assertEqual(report["counts"]["case/silent"]["proved"], 2)
        self.assertEqual(len(report["rows"]), 6)
        self.assertEqual(report["rows"][-1]["bucket"], "wrapped/single-warning/if")

    def test_old_and_new_order_required_even_for_same_text(self):
        manifest, _, old = script()
        run = run_with(manifest, [{"exception": "Mock"} for _ in manifest["sites"]])
        report = pair.score(manifest, old, run)
        self.assertEqual(report["results"]["original"]["cases"][0]["status"], "failed")
        rows = run["predictions"]["original"]
        rows[0], rows[1] = rows[1], rows[0]
        with self.assertRaises(ValueError):
            pair.score(manifest, old, run)
        rows[0], rows[1] = rows[1], rows[0]
        old["results"]["guards"]["rows"][0]["index"] += 1
        with self.assertRaises(ValueError):
            pair.score(manifest, old, run)

    def test_partial_data_never_reduces_denominator(self):
        for key in pair.VERSIONS:
            run = run_with(self.go, [self.answer])
            run["predictions"][key].clear()
            with self.assertRaises(ValueError):
                pair.score(self.go, self.prior, run)
        run = run_with(self.go, [self.answer])
        run["manifest"] = "wrong"
        with self.assertRaises(ValueError):
            pair.score(self.go, self.prior, run)

    def test_public_query_uses_only_exact_selected_fact(self):
        manifest, sources, old = script()
        calls = []

        class Mock:
            def __init__(self, files):
                self.files = files

            def at(self, file, start, end, *, facts):
                calls.append((tuple(self.files), file, start, end, facts))
                raise RuntimeError("simulated")

        run = pair.predict(manifest, sources, Mock)
        self.assertEqual(calls, [(("Page.js",), "Page.js", *s["span"], "truth")
                                 for _ in pair.VERSIONS for s in manifest["sites"]])
        report = pair.score(manifest, old, run)
        self.assertTrue(all(row["current"]["status"] == "exception"
                            for row in report["results"]["original"]["rows"]))
