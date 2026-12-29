"""Synthetic upstream metadata and simulated answers only. No engine imports."""
from copy import deepcopy
from io import BytesIO
import unittest
from unittest.mock import patch

from evaluation.quality import extra_conditions as ec


def fixture(valid="", invalid="", prefix=""):
    raw = prefix + "ruleTester.run('no-unnecessary-condition', rule, {valid: [" + valid
    return ec.inventory((raw + "], invalid: [" + invalid + "]});").encode())


def response(site, verdict="always-true", assumptions=(), reasons=()):
    offset = dict(zip(("start", "end"), site["span"]))
    data = dict(byteOffset=dict(offset), complete=verdict != "unknown", reasons=list(reasons),
                verdict=verdict, assumptions=list(assumptions))
    return dict(file="Page.ts", language="typescript", line=site["line"], byteOffset=offset,
                facts=dict(truth=data))


def panel():
    return fixture("'if (1) {}', 'const height = 2;'",
                   """{code: 'if (1) {}', options: [{checkTypePredicates: true}],
                       errors: [{messageId: 'alwaysTruthy', line: 1, column: 5, endLine: 1, endColumn: 6}]},
                      {code: 'if (0) {}', errors: [{messageId: 'alwaysFalsy', line: 1, column: 5}]},
                      {code: 'box?.row', errors: [{messageId: 'neverOptionalChain', line: 1, column: 4}]}""")


def simulated(queries):
    rows = [dict(id=site["id"], answer=response(site)) for q in queries for site in q["sites"]]
    return dict(inputs=ec._digest(ec.encode(queries)), rows=rows)


class ExtraConditionsInventory(unittest.TestCase):
    def test_silent_repeats_and_empty_slots(self):
        inputs, labels = panel()
        stats = ec.summary(inputs, labels)
        self.assertEqual(stats["cases"], {"valid": 2, "invalid": 3})
        self.assertEqual(stats["uniqueSources"], 4)
        self.assertEqual(stats["noSite"], {"valid": 1})
        self.assertEqual(stats["sites"], {"valid": 1, "invalid": 3})
        self.assertEqual(stats["pairing"], {"paired/range": 1, "paired/start": 1, "non-truth/start": 1})
        self.assertEqual(labels[2]["options"], {"checkTypePredicates": True})
        self.assertEqual(inputs[0]["source"], inputs[2]["source"])
        self.assertNotEqual(inputs[0]["id"], inputs[2]["id"])
        self.assertEqual(set(inputs[0]), {"id", "file", "source", "sites"})
        self.assertEqual(set(inputs[0]["sites"][0]), {"id", "line", "span"})

    def test_static_helper_and_tag_payload(self):
        quote = chr(96)
        prefix = ("const necessaryConditionTest=(condition:string)=>"
                  + quote + "if ($" + "{condition}) {}" + quote + ";"
                  "const unnecessaryConditionTest=(condition:string,messageId:string)=>({"
                  "code: necessaryConditionTest(condition), errors:[{line:1,column:5,messageId}]});")
        inputs, labels = fixture("necessaryConditionTest('width'), {code: noFormat" + quote + "if (0) {}" + quote + "}",
                                 "unnecessaryConditionTest('1', 'alwaysTruthy')", prefix)
        self.assertEqual([x["source"] for x in inputs], ["if (width) {}", "if (0) {}", "if (1) {}"])
        self.assertEqual(labels[1]["method"], "tag-payload")
        self.assertEqual(labels[2]["method"], "template-substitution")
        self.assertEqual(labels[2]["errors"][0]["point"], [4])
        with self.assertRaisesRegex(ValueError, "unsupported fixture"):
            fixture("render('width')")
        with self.assertRaisesRegex(ValueError, "dynamic template"):
            fixture(quote + "$" + "{render()}" + quote)

    def test_coordinates_and_utf16_surrogate_boundary(self):
        self.assertEqual(ec._offset("汉\n😀q", 2, 3), 8)
        for line, column in ((0, 1), (2, 2), (1, 0), (2, 5), (3, 1)):
            with self.assertRaises(ValueError):
                ec._offset("汉\n😀q", line, column)
        source = "/*😀*/ if (0) {}"
        _, labels = fixture(invalid="{code: '" + source + "', errors: ["
                            "{messageId:'alwaysFalsy', line:1, column:12, endLine:1, endColumn:13}]}")
        error, = labels[0]["errors"]
        self.assertEqual(error["point"], [13, 14])
        self.assertEqual(error["use"], "paired")

    def test_ambiguous_start_and_exact_span(self):
        _, labels = fixture(invalid="""{code:'if (a && b) {}', errors: [
            {messageId:'alwaysFalsy', line:1, column:5},
            {messageId:'alwaysTruthy', line:1, column:5, endLine:1, endColumn:6},
            {messageId:'alwaysTruthy', line:1, column:5, endLine:1, endColumn:7},
            {messageId:'alwaysTruthy', line:1},
            {messageId:'alwaysTruthy'},
            {messageId:'noStrictNullCheck', line:0, column:1}]}""")
        errors = labels[0]["errors"]
        self.assertEqual([e["use"] for e in errors],
                         ["ambiguous", "paired", "unmatched", "unlocated", "unlocated", "non-truth"])
        self.assertEqual(len(errors[0]["candidates"]), 2)
        self.assertEqual([e["anchor"] for e in errors[-3:]], ["line", "none", "invalid"])

    def test_comparisons_and_duplicate_directions(self):
        _, labels = fixture(invalid="""{code:'if (2 > 4) {}', errors: [
            {messageId:'comparisonBetweenLiteralTypes', data:{trueOrFalse:'false'}, line:1, column:5}]},
            {code:'if (width) {}', errors: [
            {messageId:'comparisonBetweenLiteralTypes', data:{trueOrFalse:'true'}, line:1, column:5}]},
            {code:'if (0) {}', errors: [{messageId:'alwaysFalsy', line:1, column:5},
                                       {messageId:'alwaysTruthy', line:1, column:5}]}""")
        self.assertEqual([len(c["sites"]) for c in labels], [1, 1, 1])
        self.assertEqual(labels[0]["errors"][0]["direction"], "always-false")
        self.assertEqual([e["use"] for c in labels for e in c["errors"]],
                         ["paired", "not-comparison", "duplicate", "duplicate"])

    def test_malformed_snippet_is_not_removed(self):
        inputs, labels = fixture("'if ('")
        self.assertTrue(labels[0]["parseError"])
        self.assertEqual(inputs[0]["sites"], [])
        with self.assertRaisesRegex(ValueError, "digest"):
            with patch.object(ec.Path, "read_bytes", return_value=b"changed"):
                ec._checked(ec.Path("example"), ec.SOURCE)
        with patch.object(ec.Path, "open", return_value=BytesIO()) as writer:
            ec._save(ec.Path("example"), [])
            writer.assert_called_once_with("xb")


class ExtraConditionsAnswers(unittest.TestCase):
    def test_wording_and_assumptions(self):
        site = dict(line=1, span=[4, 5])
        for terms, category in (([], "plain"), (["normal evaluation"], "normal"),
                                (["normal evaluation", "builtins"], "normal-plus"), (["builtins"], "other")):
            self.assertEqual(ec._project(site, response(site, assumptions=terms)), (category, "always-true"))
        self.assertEqual(ec._project(site, response(site, "unknown", reasons=["scope"])), ("unknown", None))
        for answer in (response(site, "unknown"), response(site, reasons=["scope"]),
                       response(site, assumptions=[" "]), response(site, "other"), []):
            self.assertEqual(ec._project(site, answer), ("invalid", None))

    def test_location_and_other_facts(self):
        site = dict(line=1, span=[0, 1])
        answer = response(site)
        answer["facts"]["truth"]["byteOffset"]["start"] = False
        self.assertEqual(ec._project(site, answer)[0], "misplaced")
        answer = response(site)
        answer["byteOffset"]["end"] = 2
        self.assertEqual(ec._project(site, answer)[0], "misplaced")
        for key, value in (("line", True), ("file", "Other.ts"), ("language", "javascript")):
            self.assertEqual(ec._project(site, {**response(site), key: value})[0], "misplaced")
        answer = response(site)
        answer["facts"]["guards"] = answer["facts"].pop("truth")
        self.assertEqual(ec._project(site, answer)[0], "invalid")

    def test_paired_directions_kept_separate_from_silence(self):
        inputs, labels = panel()
        score = ec.score(inputs, labels, simulated(inputs))
        self.assertEqual(score["paired"], {"range/plain/agree": 1, "start/plain/opposite": 1})
        self.assertEqual(score["evidence"]["silent/plain/always-true"], 1)
        self.assertEqual(score["evidence"]["unpaired/plain/always-true"], 1)
        self.assertEqual(len(score["cases"]), 5)
        self.assertEqual(score["cases"][1]["sites"], [])
        self.assertEqual(score["cases"][4]["errors"][0]["use"], "non-truth")

    def test_mock_query_contract_and_local_failures(self):
        inputs, labels = panel()
        seen = []

        class Fake:
            def __init__(self, files):
                self.files = files

            def at(self, file, start, end, *, facts):
                seen.append((self.files, file, start, end, facts))
                if len(seen) == 2:
                    raise RuntimeError("private text")
                return response(dict(line=1, span=[start, end]), "unknown", reasons=["unmodeled"])

        answers = ec._query(inputs, Fake)
        self.assertEqual(seen, [({q["file"]: q["source"]}, q["file"], *s["span"], "truth")
                                for q in inputs for s in q["sites"]])
        self.assertEqual(answers["rows"][1]["answer"], {"exception": "RuntimeError"})
        result = ec.score(inputs, labels, answers)
        self.assertEqual(result["paired"], {"range/exception/-": 1, "start/unknown/-": 1})
        self.assertEqual(sum(result["evidence"].values()), 4)

    def test_mismatches_fail_closed(self):
        inputs, labels = panel()
        answers = simulated(inputs)
        for rows in (answers["rows"][:-1], list(reversed(answers["rows"])), answers["rows"] * 2):
            with self.assertRaisesRegex(ValueError, "positions"):
                ec.score(inputs, labels, dict(answers, rows=rows))
        with self.assertRaisesRegex(ValueError, "input"):
            ec.score(inputs, labels, dict(answers, inputs="changed"))
        changed = deepcopy(labels)
        changed[0]["sites"][0]["line"] += 1
        with self.assertRaisesRegex(ValueError, "label"):
            ec.score(inputs, changed, answers)


if __name__ == "__main__":
    unittest.main()
