"""The public report is mutable, independent of container reuse inside the solver."""
from collections import Counter
from copy import deepcopy
import re
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector
from jstring.bindings import Bindings
from jstring.control import ControlFlow
from jstring.review import PreparedBase, review
from jstring.inspection import STRUCTURAL
from tests.test_review_pending import CODE, BASE, HEAD


def containers(obj):
    if type(obj) in (dict, list):
        yield id(obj)
        for child in obj.values() if type(obj) is dict else obj:
            yield from containers(child)


def positions(file, source, pattern=rb"\btotal\b"):
    result = []
    for hit in re.finditer(pattern, source):
        item = dict(text=hit[0].decode(), range={"byteOffset": {"start": hit.start(), "end": hit.end()}})
        result.append(dict(item, file=file, ruleId="drawing", metaVariables={"single": {"X": item}}))
    return result


class ReportOwnership(TestCase):
    def separate(self, report):
        seen = {}
        for i, item in enumerate(report["items"]):
            for side in ("before", "after"):
                if side not in item:
                    continue
                for name, data in item[side]["facts"].items():
                    key = i, side, name
                    for identity in containers(data):
                        self.assertEqual(seen.setdefault(identity, key), key)

    def test_locations_are_not_shared_between_flow_and_control_or_symbols(self):
        report = review(None, BASE)
        data = report["items"][0]["after"]["facts"]
        expected = deepcopy(data)
        data["flow"]["blocks"][0]["byteOffset"]["start"] = -12
        data["flow"]["variables"][0]["declaration"]["byteOffset"]["end"] = -5
        self.assertEqual(data["control"], expected["control"])
        self.assertEqual(data["symbols"], expected["symbols"])
        self.separate(report)

    def test_different_points_of_one_cfg_do_not_alias(self):
        records = positions("lesson.py", CODE)
        self.assertEqual(len(records), 2)
        report = review(None, BASE, records, facts="control,symbols", captures="X")
        a, b = [r["after"]["facts"] for r in report["items"]]
        expected = deepcopy(b)
        a["control"]["blocks"][0]["byteOffset"].clear()
        a["control"]["edges"].clear()
        self.assertEqual(b, expected)
        self.separate(report)

    def test_order_and_mixed_reports(self):
        records = positions("lesson.py", CODE)
        for facts in ("control,ir", "ir,control", "value,state", "state,value", "dominance",
                      "reaching", "aliases", "relations", "all", "full"):
            with self.subTest(facts=facts):
                for selection in (records[:1], records, records[::-1], 2*records):
                    report = review(None, BASE, selection, facts=facts, captures="X", include_values=True)
                    self.separate(report)

    def test_nested_flow_and_multiple_owners(self):
        cases = {
            "Paint.java": b"class Paint {int draw(int n){try{ if(n>0)return n;} finally{n=n+2;} return n;}}",
            "view.py": b"def draw(n):\n    x=n\n    if x > 1:\n        x=x+2\n    return x\n",
            "view.js": b"function draw(n){let x=n;let marker={};let point=marker;point.x=x;return x;}",
        }
        for file, source in cases.items():
            records = positions(file, source, rb"\b(n|x|point|marker)\b")
            for group in ("ir,control,dominance,flow,reaching,initialization,relations,slice,aliases",
                          "syntax,symbols,control,flow,calls", "state", "full"):
                with self.subTest(file=file, group=group):
                    report = review(None, {file: source}, records, facts=group, captures="X")
                    self.separate(report)

    def test_finally_one_position_first(self):
        file = "Paint.java"
        src = b"class Paint {int draw(int n){try{ if(n>0)return n;} finally{n=n+2;} return n;}}"
        row = positions(file, src, rb"\bn\b")[-3]
        self.assertEqual(row["range"]["byteOffset"]["start"], src.index(b"n=n+2"))
        for header in ("ir", "dominance"):
            report = review(None, {file:src}, [row], captures="X", facts=header+",reaching")
            facts = report["items"][0]["after"]["facts"]
            blocks = facts["reaching"]["selectedBlocks"]
            self.assertTrue(blocks)
            facts[header]["selectedBlocks"].clear()
            self.assertTrue(blocks)
            self.separate(report)

    def test_shared_failure_diagnostics_remain_visible(self):
        for file, source in (("post.js", b"function draw(n){with(n){n=n+2;}return n;}"),
                             ("post.c", b"int p(int n){goto t;t:return n;}")):
            records = positions(file, source, rb"\bn\b")
            for selected in ("state", "ir,state", "state,ir"):
                r = review(None, {file:source}, records, facts=selected, captures="X")
                first, last = (r["items"][i]["after"]["facts"] for i in (0,-1))
                self.assertTrue(first["state"]["reasons"])
                first["state"]["reasons"].clear()
                self.assertTrue(last["state"]["reasons"])
                if "ir" in first:
                    self.assertTrue(first["ir"]["reasons"])
                self.separate(r)

    def test_both_revisions_and_cache_hits(self):
        with TemporaryDirectory() as path:
            prepared = PreparedBase(BASE)
            for files in (BASE, HEAD):
                for pending in (False, True):
                    options = dict(prepared_base=prepared, cache_dir=path, pending_only=pending)
                    first = review(BASE, files, **options)
                    reference = deepcopy(first)
                    self.separate(first)
                    if first["items"]:
                        first["items"][0]["before"]["facts"]["control"]["blocks"].clear()
                        self.assertEqual(first["items"][0]["after"], reference["items"][0]["after"])
                    again = review(BASE, files, **options)
                    self.assertEqual(again, reference)
                    self.separate(again)

    def test_whole_unit_renders_the_binding_table_once(self):
        counts = Counter()
        original_symbols, original_control = Bindings.describe, ControlFlow.describe

        def symbols(view, node):
            counts["symbols"] += 1
            return original_symbols(view, node)

        def control(view, node, **kwargs):
            counts["control"] += 1
            return original_control(view, node, **kwargs)

        with patch.object(Bindings, "describe", symbols), patch.object(ControlFlow, "describe", control):
            answer = review(None, BASE)
        self.assertEqual(counts, Counter(symbols=1, control=1))
        self.assertEqual(answer["analyses"], list(STRUCTURAL))
        self.assertEqual(answer, review(None, BASE, facts=STRUCTURAL))
        reference = answer["items"][0]["after"]["facts"]
        self.assertEqual(reference, review(None, BASE, facts=STRUCTURAL[::-1])["items"][0]["after"]["facts"])

    def test_subselection_cannot_replace_whole_bindings(self):
        source = "def paint(a,b):\n    x=a+1\n    y=b+1\n    return x+y\n"
        file = "paper.py"
        start = source.rindex("x")
        reference = Inspector({file:source}).at(file, start, start+1, facts="flow")["facts"]["flow"]
        self.assertEqual(len(reference["variables"]), 4)
        for facts in ("control,symbols,flow", "symbols,flow", "control,flow"):
            result = Inspector({file:source}).at(file, start, start+1, facts=facts)["facts"]
            self.assertEqual(result["flow"], reference)
            if "symbols" in result:
                self.assertEqual(len(result["symbols"]["symbols"]), 1)

    def test_do_not_materialize_suppressed_rows_or_unrequested_graphs(self):
        with patch("jstring.review._published", side_effect=AssertionError("rendered a skipped site")):
            self.assertEqual(review(BASE, BASE, pending_only=True)["items"], [])
        with patch.object(ControlFlow, "describe", side_effect=AssertionError("unexpected CFG")):
            report = review(None, BASE, facts="syntax,symbols")
            self.assertEqual(set(report["analyses"]), {"syntax", "symbols"})
