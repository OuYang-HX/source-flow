"""Scoring and independent call-frame tests without the new populations."""
from unittest import TestCase

from jstring import Inspector
from jstring.architecture import Architecture

from evaluation.quality import chapter_probe, easel_probe as probe, route_audit
from evaluation.quality.replay import _json


def _span(text, word):
    start = text.encode().index(word.encode())
    return [start, start + len(word.encode())]


class EaselTests(TestCase):
    def test_independent_invocations_agree_on_local_state(self):
        entry = "def grid(a, b):\n    cell(b, a)\n    cell(not b, not a)"
        helper = "def cell(p, q):\n    if p: ink(q, p)"
        target = "def ink(x, y): return"
        source = "# 图\n" + "\n\n".join((entry, helper, target))
        path = "grid.py"
        case = dict(id="p", source=source, language="python", inputs=2, file=path,
                    entry=_span(source, entry), components=[_span(source, target)])
        checked = route_audit.declarations(case)
        self.assertEqual(checked, dict(rows=[[0, 1, 2, 3]], witnesses=[dict(
            sites=[_span(source, "cell(not b, not a)"), _span(source, "ink(q, p)")], inputRows=[0, 3, 3])]))
        case.update(caller=[path, *case["entry"]], sources={path: source},
                    targets=[[path, *case["components"][0]]])
        job = probe.job("canvas", case)
        self.assertEqual(set(job), {"id", "caller", "sources", "targets"})
        scope = Architecture(Inspector(job["sources"]))
        reply = chapter_probe._ask(scope, probe.question(job, "after"))
        hits = chapter_probe._points([case])["p"]
        self.assertEqual(checked, probe._components(case, reply, "after", hits))
        reply["routeSites"][0]["caller"] = reply["routeSites"][0]["target"]
        with self.assertRaisesRegex(ValueError, "disconnected"):
            probe._components(case, reply, "after", hits)

    def test_component_reason_stays_out_of_solver(self):
        src = dict(id="a", caller=["p", 0, 2], sources={"p": "ab"}, targets=[["p", 3, 6]])
        self.assertEqual(probe.job("canvas", dict(src, expected="all", model="platform")),
                         probe.job("canvas", dict(src, expected="none", model="runtime")))
        self.assertTrue(probe._positive(dict(model="platform", expected="some")))
        self.assertFalse(probe._positive(dict(model="runtime", expected="some")))
        self.assertEqual(probe.project({"records": []}), [])

    def test_guards_need_two_separate_records(self):
        case = dict(group="protection")
        items = [dict(needsReview=True, before={}), dict(needsReview=True, after={})]
        expected = dict(sent=True, outcome="refused")
        self.assertEqual(probe._edit(case, dict(items=items)), expected)
        items[0]["after"] = {}
        self.assertEqual(probe._edit(case, dict(items=items))["outcome"], "failed")

    def test_sides_omit_labels(self):
        row = dict(source="SELECT 2+5;", start=7, end=10, value=7)
        case = dict(id="a", language="sql", file="a.sql", before=row, after=row, expected="equal",
                    group="regular", family="leaf", split="calibration")
        inputs, label = probe._parts("surround", case)
        self.assertEqual(label, dict(id="a", expected="equal", before=7, after=7))
        for item in (inputs, probe.job("surround", case)):
            self.assertNotIn(b'"value"', _json(item))
            self.assertNotIn(b'"expected"', _json(item))
        self.assertEqual(len(probe.rules("border")), 50)
        self.assertEqual(len(probe.rules("surround")), 11)
        self.assertEqual(probe.rules("canvas"), chapter_probe.RULES)
