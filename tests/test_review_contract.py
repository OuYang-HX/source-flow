"""Record contracts are rebound independently to each immutable revision."""
from copy import deepcopy
import json
import unittest
from unittest.mock import patch

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_context import context_json, context_pages
from tests.test_argument_returns import FACT, OPTION, PY

SAMPLES = (
    (FACT, OPTION, "a.py", PY, "dot"),
    (FACT, {"boundary": "function"}, "a.py", "def line(x):\n    mark=8+x\n    return mark\n", "mark"),
    (FACT, {"boundary": "function", "returns": "expressions"}, "a.py",
     "def pick(x,y): return y+2\ndef line(x):\n    mark=pick(x,7)\n    return mark\n", "mark"),
    ("invocations", {"maximum": 2}, "a.py",
     "def draw():\n    for j in range(4):\n        paint(j)\n", "paint(j)"),
    ("truth", {"model": "java32"}, "A.java", "class A { boolean p(){return 13*9==117;} }", "13*9==117"),
    ("number_bits", {"required": "mathematical-integer", "scope": "expression", "budget": "subtree"},
     "a.js", "const r=(2345678 << 3);", "2345678 << 3"),
    ("sql_logic", {"dialect": "sqlite", "builtins": "standard"},
     "a.sql", "SELECT 13725 + 922;", "SELECT 13725 + 922;"),
    ("stable_constraints", {"copies": "piecewise"}, "A.java",
     "class A { int p(byte x){int b=(byte)(x+1); return b-x;} }", "b-x"),
)


def record(path, source, text, rule="paint", *, start=None):
    if start is None:
        start = source.encode().rindex(text.encode())
    item = dict(text=text, range=dict(byteOffset=dict(start=start, end=start+len(text.encode()))))
    return dict(item, file=path, ruleId=rule, metaVariables=dict(single=dict(X=item)))


def _containers(value):
    if type(value) in (dict, list):
        yield id(value)
        for item in value.values() if type(value) is dict else value:
            yield from _containers(item)


class ReviewContracts(unittest.TestCase):
    def test_all_options_match_strict_decisions(self):
        for fact, opt, path, source, text in SAMPLES:
            with self.subTest(fact=fact, options=opt):
                data = {path: source.encode()}
                pos = data[path].rindex(text.encode())
                request = Request(path, pos, pos+len(text.encode()), fact, opt)
                expected = Inspector(data).decide(request).answer["facts"]
                self.assertTrue(expected[fact]["complete"])
                rows = [record(path, source, text, rule=label) for label in ("one", "two")]
                report = review(data, data, rows, before_records=rows, facts=fact, contract=opt,
                                captures="X", include_values=True)
                self.assertTrue(report["contractApplied"])
                decisions = []
                for item in report["items"]:
                    self.assertEqual(item["needsReview"], bool(expected[fact].get("assumptions")))
                    for side in ("before", "after"):
                        answer = item[side]["facts"]
                        self.assertEqual(answer, expected)
                        decisions.extend(_containers(answer))
                self.assertEqual(len(decisions), len(set(decisions)))
                page = json.loads(context_json(report))
                self.assertTrue(page["contractApplied"])
                self.assertEqual(len(page["items"]), report["summary"]["needsReview"])

    def test_same_position_after_motion_redirect_or_unknown_helper(self):
        files = {"a.py": PY.encode()}
        baseline = [record("a.py", PY, "dot")]
        for source, expected in (
                (PY, "unchanged"), ("\n"+PY, "unchanged"),
                (PY.replace("return y", "return x"), "impacted"),
                (PY.replace("return y", "return x+y"), "unresolved")):
            for paired in (False, True):
                with self.subTest(source=source, paired=paired):
                    rows = [record("a.py", source, "dot")]
                    opts = dict(facts=FACT, captures="X", before_records=baseline if paired else None,
                                contract=OPTION, incremental_syntax=True)
                    after = {"a.py": source.encode()}
                    full = review(files, after, rows, **opts)
                    item, = full["items"]
                    self.assertEqual(item["status"], expected)
                    pending = review(files, after, rows, pending_only=True, **opts)
                    self.assertEqual(pending, dict(full, pendingOnly=True,
                                                  items=[] if expected == "unchanged" else [item]))
                    self.assertEqual(list(context_pages(full)), list(context_pages(pending)))

    def test_default_and_selected_models_stay_distinct(self):
        files = {"a.py": PY.encode()}
        rows = [record("a.py", PY, "dot")]
        for opt, status in ((None, "unresolved"), (OPTION, "unchanged"), (None, "unresolved")):
            report = review(files, files, rows, captures="X", facts=FACT, contract=opt)
            self.assertEqual("contractApplied" in report, bool(opt))
            self.assertEqual(report["summary"]["byStatus"], {status: 1})

    def test_missing_node_is_not_an_ordinary_fact(self):
        files = {"a.py": PY.encode()}
        rows = [record("a.py", PY, "ot")]
        report = review(files, files, rows, captures="X", facts=FACT, contract=OPTION)
        item, = report["items"]
        self.assertEqual(item["status"], "unresolved")
        answer = item["after"]["facts"][FACT]
        self.assertFalse(answer["complete"])
        self.assertEqual(answer["status"], "invalid_input")
        self.assertNotIn("paths", answer)
        self.assertEqual(len(json.loads(context_json(report))["items"]), 1)

    def test_errors_and_ambiguous_rows_stay_visible(self):
        rows = [record("a.py", PY, "dot")]
        files = {"a.py": PY.encode()}
        with patch("jstring.argument_returns._selection", side_effect=ValueError("unexpected selector")):
            with self.assertRaisesRegex(ValueError, "unexpected selector"):
                review(files, files, rows, captures="X", facts=FACT, contract=OPTION)
        for before in (rows*2, None):
            report = review(files, files, rows*2, before_records=before,
                            captures="X", facts=FACT, contract=OPTION, pending_only=True)
            self.assertTrue(report["items"])
            self.assertTrue(all(item["needsReview"] for item in report["items"]))
        stale = deepcopy(rows)
        stale[0]["metaVariables"]["single"]["X"]["text"] = "old"
        with self.assertRaises(ValueError):
            review(files, files, stale, captures="X", facts=FACT, contract=OPTION)

    def test_validate_even_without_records_and_before_iterating(self):
        for fact, opt in (
                (None, OPTION), ("value", OPTION), ("value,truth", {"model": "java32"}),
                (FACT, []), (FACT, {}), (FACT, {"returns": "expressions"}),
                ("input_transfer", {"entry": {"file": "a.py", "start": 1, "end": 3}}),
                ("invocations", {"maximum": True}), ("invocations", {"maximum": "010"}),
                ("truth", {"model": "java64"}), ("number_bits", {"required": []}),
                ("stable_constraints", {"copies": "loose"}), ("sql_logic", {"dialect": "sqlite"})):
            with self.subTest(fact=fact, opt=opt):
                with self.assertRaises(ValueError):
                    review({}, {}, [], captures="X", facts=fact, contract=opt)
        with self.assertRaises(ValueError):
            review({}, {}, facts=FACT, contract=OPTION)
        with self.assertRaises(ValueError):
            review({}, {}, [], captures="X", facts=FACT, contract=OPTION, cache_dir="unused")
        options = dict(OPTION)

        def changing():
            options.clear()
            yield record("a.py", PY, "dot")

        files = {"a.py": PY.encode()}
        self.assertEqual(review(files, files, changing(), captures="X", facts=FACT,
                                contract=options)["summary"]["needsReview"], 0)

    def test_contract_summary_redacts_value_and_guard_data(self):
        for fact, options, path, source, text in SAMPLES:
            with self.subTest(fact=fact, options=options):
                data = {path: source.encode()}
                rows = [record(path, source, text)]
                args = dict(facts=fact, contract=options, captures="X")
                concise = review(None, data, rows, **args)
                detailed = review(None, data, rows, include_values=True, **args)
                public = concise["items"][0]["after"]["facts"][fact]
                self.assertFalse({"maxCount", "minCount", "mathValue", "storedValue", "operations",
                                  "value", "verdict", "values", "interval"} & public.keys())
                for report in (concise, detailed):
                    page = context_json(report)
                    self.assertNotIn(b"2345678", page)
                    self.assertNotIn(b"13725", page)
                    self.assertNotIn(b"14647", page)
                    summary = json.loads(page)["items"][0]["after"]["facts"][fact]
                    if fact in {"invocations", "number_bits"} or "boundary" in options:
                        self.assertEqual(summary["comparison"], public["comparison"])
                        public["comparison"] = {"untrusted": "do-not-emit"}
                        self.assertNotIn(b"do-not-emit", context_json(concise))
                        public["comparison"] = detailed["items"][0]["after"]["facts"][fact]["comparison"]

    def test_number_summary_keeps_only_a_typed_comparison(self):
        fact, options, path, source, text = SAMPLES[5]
        report = review(None, {path: source.encode()}, [record(path, source, text)],
                        facts=fact, contract=options, captures="X", include_values=True)
        raw = report["items"][0]["after"]["facts"][fact]
        raw["comparison"]["extra"] = "do-not-emit"
        self.assertNotIn(b"do-not-emit", context_json(report))
        raw["comparison"]["effect"] = ["do-not-emit"]
        self.assertNotIn(b"do-not-emit", context_json(report))
        raw["comparison"] = None
        self.assertIsNone(json.loads(context_json(report))["items"][0]["after"]["facts"][fact]["comparison"])

    def test_new_threshold_or_window_does_not_reuse_an_old_answer(self):
        fact, _, path, source, text = SAMPLES[3]
        data = {path: source.encode()}
        rows = [record(path, source, text)]
        for limit, expected in ((2, "over-limit"), ("4", "within-limit"), (1, "over-limit")):
            report = review(data, data, rows, captures="X", facts=fact, contract={"maximum": limit})
            item, = report["items"]
            self.assertTrue(item["needsReview"])
            self.assertEqual(item["after"]["facts"][fact]["comparison"], expected)

    def test_many_spans_and_repeated_labels(self):
        path = "Paper.java"
        source = "class Paper {\n"
        records = []
        for index in range(265):
            source += "    boolean draw" + str(index) + "(){ return 8>3; }\n"
            records.append(record(path, source, "8>3"))
        data = {path: (source+"}\n").encode()}
        windows = []
        decide = Inspector.decide_many

        def count(view, batch):
            windows.append(len(batch))
            return decide(view, batch)

        with patch.object(Inspector, "decide_many", count):
            report = review(None, data, records+records, facts="truth",
                            captures="X", contract={"model": "java32"})
        self.assertEqual(windows, [256, 9])
        self.assertEqual(report["summary"]["total"], 530)
        self.assertLess(len(json.loads(context_json(report))["items"]), 530)
        pages = list(context_pages(report))
        self.assertEqual(sum(len(json.loads(page)["items"]) for page in pages), 530)
        self.assertTrue(all(len(page) <= 65536 for page in pages))

    def test_whole_match_is_explicit_and_checks_source(self):
        files = {"a.py": PY.encode()}
        row = record("a.py", PY, "dot")
        del row["metaVariables"]
        opts = dict(whole_match=True, facts=FACT, contract=OPTION)
        report = review(files, files, [row], before_records=[row], **opts)
        self.assertEqual(report["items"][0]["capture"], "@match")
        self.assertEqual(report["summary"]["byStatus"], {"unchanged": 1})
        with self.assertRaises(TypeError):
            review(files, files, [row], whole_match=1)
        with self.assertRaises(ValueError):
            review(files, files, [row], captures="X", **opts)
        with self.assertRaises(ValueError):
            review(files, files, whole_match=True)
        with self.assertRaises(ValueError):
            review(files, files, [row])
        for bad in (dict(row, text="old"), dict(row, language="Java")):
            with self.assertRaises(ValueError):
                review(files, files, [bad], **opts)
        # A named capture inside the record does not change the chosen span.
        original = record("a.py", PY, "return dot")
        original["metaVariables"]["single"]["X"] = row
        whole = review(None, files, [original], whole_match=True, facts=FACT)
        part = review(None, files, [original], captures="X", facts=FACT)
        self.assertNotEqual(whole["items"][0]["after"]["byteOffset"],
                            part["items"][0]["after"]["byteOffset"])
