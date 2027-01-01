"""Review exact expression agreement at inert drawing arguments."""

import argparse
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from jstring import review_cli
from jstring.git_snapshot import GitPair

from jstring import Inspector, Reason, Request
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from tests.test_review_contract import record


_FACT = "argument_sources"
_QUEUE = "argument-agreement"
_LOCAL = dict(boundary="function", selection="argument", agreement="expressions")
_SNAPSHOT = dict(boundary="snapshot", selection="argument", returns="locals",
                 resolution="direct-names", operators="eager", callerIndex="by-name",
                 agreement="expressions")
_PY = "Panel.py"
_JAVA = "Panel.java"


def _paint(left, right):
    return f"""def paint(light):
    base = {left}
    copy = base
    if light:
        tone = copy
    else:
        tone = {right}
    mark(tone)
"""


def _java(right):
    return f"""class Panel {{
    static void paint(boolean light) {{
        int base = 3 + 5;
        int copy = base;
        int tone;
        if (light) {{ tone = copy; }} else {{ tone = {right}; }}
        mark(tone);
    }}
}}"""


def _report(source, *, file=_PY, contract=_LOCAL, old=None):
    return review({file: old.encode()} if old else None, {file: source.encode()},
                  [record(file, source, "tone")],
                  before_records=[record(file, old, "tone")] if old else None,
                  captures="X", facts=_FACT, contract=dict(contract))


def _fact(report):
    return report["items"][0]["after"]["facts"][_FACT]


def _decision(source, contract):
    start = source.encode().rindex(b"tone")
    request = Request(_PY, start, start + 4, _FACT, contract)
    return Inspector({_PY: source}).decide(request)


class OriginAgreement(TestCase):
    def check_queue(self, report, *, deferred):
        prior = deepcopy(report)
        items, counts = select(report, _QUEUE)
        self.assertEqual(items, [] if deferred else report["items"])
        self.assertEqual(counts["deferred"], int(deferred))
        page = json.loads(context_json(report, queue=_QUEUE))
        self.assertEqual(page["queue"], counts)
        self.assertEqual(len(page["items"]), len(items))
        self.assertEqual(report, prior)

    def check_literals(self, report, comparison):
        fact = _fact(report)
        self.assertTrue(fact["complete"], fact.get("reasons"))
        agreement = fact["agreement"]
        self.assertEqual((agreement["model"], agreement["comparison"]), ("expressions", comparison))
        self.assertIs(type(agreement["choices"]), int)
        self.assertGreater(agreement["choices"], 0)
        classes = agreement["classes"]
        self.assertEqual(len(classes), len(fact["nodes"]))
        self.assertTrue(all(c is None or type(c) is int for c in classes))
        if comparison == "uniform":
            self.assertIs(type(classes[fact["root"]]), int)
        else:
            self.assertIsNone(classes[fact["root"]])
        self.check_queue(report, deferred=comparison == "uniform")
        self.assertEqual(select(report, "argument-inputs")[0], report["items"])

    def test_copy_and_grouping_preserve_ordered_expressions(self):
        for file, source in ((_PY, _paint("3 + 5", "((3) + 5)")), (_JAVA, _java("(3 + 5)"))):
            with self.subTest(file=file):
                report = _report(source, file=file)
                self.check_literals(report, "uniform")
                fact = _fact(report)
                tokens = {}
                for index, node in enumerate(fact["nodes"]):
                    if node["kind"] == "literal":
                        pos = node["site"]["byteOffset"]
                        token = source.encode()[pos["start"]:pos["end"]]
                        tokens.setdefault(token, set()).add(fact["agreement"]["classes"][index])
                self.assertEqual(set(tokens), {b"3", b"5"})
                self.assertEqual([len(ids) for ids in tokens.values()], [1, 1])
                self.assertTrue(tokens[b"3"].isdisjoint(tokens[b"5"]))

    def test_no_constant_folding_or_token_normalization(self):
        for left, right in (("3 + 5", "5 + 3"), ("3 + 5", "3 - 5"), ("3 + 5", "8"),
                            ("'gold'", "'grey'"), ("'gold'", '"gold"'),
                            ("(2 + 3) + 4", "2 + (3 + 4)")):
            with self.subTest(left=left, right=right):
                options = dict(_LOCAL, operators="eager")
                self.check_literals(_report(_paint(left, right), contract=options), "divergent")
        self.check_literals(_report(_java("5 + 3"), file=_JAVA), "divergent")

    def test_default_operators_leave_subtraction_open(self):
        report = _report(_paint("3 + 5", "3 - 5"))
        self.assertEqual(_fact(report)["agreement"]["comparison"], "unknown")
        self.check_queue(report, deferred=False)

    def test_literal_text_is_not_published(self):
        private = "hiddenUltramarine"
        source = _paint(repr(private), repr(private))
        decision = _decision(source, _LOCAL)
        self.assertEqual(decision.reason, Reason.SOLVED)
        report = _report(source)
        self.check_literals(report, "uniform")
        for obj in (decision.to_dict(), report, json.loads(context_json(report))):
            self.assertNotIn(private, json.dumps(obj))

    def test_open_and_incomplete_sources_stay_visible(self):
        for expr, comparison in (("light", "input"), ("blend(light)", "unknown")):
            with self.subTest(expr=expr):
                source = f"def paint(light):\n    tone = {expr}\n    mark(tone)\n"
                report = _report(source)
                fact = _fact(report)
                self.assertEqual(fact["agreement"]["comparison"], comparison)
                self.assertIs(fact["complete"], comparison == "input")
                self.check_queue(report, deferred=False)
        self.check_queue(_report(_paint("6", "6"), old=_paint("6", "7")), deferred=False)

    def test_snapshot_callers_and_returned_copy(self):
        source = """def swatch(ink):
    saved = ink
    return saved
def paint(base):
    tone = swatch(base)
    mark(tone)
def easel():
    paint(3 + 5)
def canvas():
    rim = 3 + 5
    paint(rim)
"""
        self.check_literals(_report(source, contract=_SNAPSHOT), "uniform")
        changed = source.replace("rim = 3 + 5", "rim = 5 + 3")
        self.check_literals(_report(changed, contract=_SNAPSHOT), "divergent")

    def test_contract_is_explicit_and_exclusive(self):
        source = _paint("1", "1")
        for options in (
            dict(boundary="function", agreement="expressions"),
            dict(_LOCAL, agreement=True), dict(_LOCAL, agreement="values"),
            dict(_LOCAL, choices="boolean-text"), dict(_SNAPSHOT, effects="scalar-aliases"),
            dict(_SNAPSHOT, minParameter=0, maxParameter=4, minAllowed=0, maxAllowed=4),
        ):
            with self.subTest(options=options):
                self.assertEqual(_decision(source, options).reason, Reason.INVALID_INPUT)
        ordinary = _report(source, contract=dict(boundary="function", selection="argument"))
        self.assertNotIn("agreement", _fact(ordinary))
        self.assertEqual(select(ordinary, "argument-inputs")[0], ordinary["items"])

    def test_corrupt_class_numbers_cannot_defer(self):
        original = _report(_paint("3 + 5", "3 + 5"))
        self.check_queue(original, deferred=True)
        for bad in (True, -1, None, 10 ** 20):
            with self.subTest(bad=bad):
                edited = deepcopy(original)
                fact = _fact(edited)
                fact["agreement"]["classes"][fact["root"]] = bad
                self.check_queue(edited, deferred=False)
        for edit in ("truncated", "choice-count", "merged-operator"):
            with self.subTest(edit=edit):
                edited = deepcopy(original)
                fact = _fact(edited)
                proof = fact["agreement"]
                if edit == "truncated":
                    proof["classes"].pop()
                elif edit == "choice-count":
                    proof["choices"] = False
                else:
                    proof["classes"] = [0] * len(fact["nodes"])
                self.check_queue(edited, deferred=False)
        divergent = _report(_paint("3 + 5", "3 - 5"), contract=dict(_LOCAL, operators="eager"))
        _fact(divergent)["agreement"]["comparison"] = "uniform"
        self.check_queue(divergent, deferred=False)

    def test_token_budget_is_separate_from_source_graph(self):
        expr = repr("j" * 4100)
        report = _report(_paint(expr, expr))
        fact = _fact(report)
        self.assertEqual(fact["agreement"]["comparison"], "unknown")
        self.check_queue(report, deferred=False)

        # Some parsers reject the long literal before the projection.
        # Also check the independent projection budget on a complete graph.
        from jstring.origin_agreement import project
        decision = _fact(_report(_paint("'j'", "'j'")))
        leaf = next(r for r in decision["nodes"] if r["kind"] == "literal")
        leaf["site"]["byteOffset"] = {"start": 0, "end": 4100}
        project(Inspector({_PY: expr}), decision)
        self.assertTrue(decision["complete"])
        self.assertEqual(decision["agreement"]["comparison"], "unknown")
        self.assertIn("budget", decision["agreement"]["reason"])

    def test_cli_requires_opt_in_on_whole_arguments(self):
        parser = argparse.ArgumentParser()
        review_cli.add_review(parser.add_subparsers())
        src = _paint("3 + 5", "3 + 5")
        pair = GitPair(None, "2"*40, {}, {_PY: src.encode()})
        with TemporaryDirectory() as temp:
            matches = Path(temp)/"marks.json"
            matches.write_text(json.dumps(record(_PY, src, "tone")), encoding="utf-8")

            def options(spec):
                return parser.parse_args([
                    "review", "--after", str(matches), "--capture", "X", "--queue", _QUEUE,
                    "--format", "context", "--facts", _FACT, "--contract", json.dumps(spec),
                    "--", _PY])

            params = options(dict(boundary="function", selection="argument"))
            with self.assertRaisesRegex(ValueError, "--queue"):
                params.run(params)
            with patch("jstring.git_snapshot.read_pair", return_value=pair), patch(
                    "jstring.review_cli._write_output") as write:
                params = options(_LOCAL)
                params.run(params)
                self.assertEqual(json.loads(write.call_args.args[0])["queue"]["deferred"], 1)
