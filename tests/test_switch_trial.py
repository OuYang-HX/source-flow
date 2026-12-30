"""Only small, self-authored layout examples. No archive or external tool needed."""
from __future__ import annotations

from copy import deepcopy
import json
import unittest

from evaluation.cwe.suite import Member, SuiteCase
from evaluation.quality import switch_trial as trial
from jstring import Inspector
from jstring.structure import position


def _observe(java, *, reverse=False, skip=False):
    source = java.encode()
    root = Inspector({"Grid.java": source}).evaluator.root_of("Grid.java")
    spans = [s.byte_range for s in trial._nodes(root)]
    return trial._inspect({"Grid.java": source}, {"Grid.java": [] if skip else spans},
                          candidate=False, reverse=reverse)


def _case(number, cwe, *lines):
    return SuiteCase(number, cwe, (Member(f"CWE{cwe}_Layout__grid_01.java", lines),))


def _route(node, groups):
    rows = [dict(labels=[position(label)], empty=empty, fallsThrough=None if empty else False)
            for _, label, empty in groups]
    rows[-1]["fallsThrough"] = False
    return dict(kind="switch-routes", complete=True, defaultComplete=True, hasDefault=True,
                reasons=[], groups=rows, **position(node))


_GRID = """class Grid {
  void bad(int n) {
    switch(n) {
      case 0:
      case 1: switch (n) { default: break; }
      case 2: n++;
    }
  }
  void good1(int n) {
    switch(n) {case 0: break; default: break;}
  }
  void good2() {}
  void paint(int n) {switch(n) { case 0: break; }}
}
"""


class SwitchTrial(unittest.TestCase):
    def test_complete_manifest_projection_and_mixed_case_rejection(self):
        cases = [_case(i, cwe) for i, cwe in enumerate([478, 484] * 17)]
        self.assertEqual(trial._frame(cases + [_case(99, 1)]), cases)
        with self.assertRaises(ValueError):
            trial._frame(cases[:-1])
        foreign = SuiteCase(0, 478, cases[0].files + cases[1].files)
        with self.assertRaises(ValueError):
            trial._frame([foreign, *cases[1:]])

    def test_anchor_is_utf8_exact_and_not_deduplicated_silently(self):
        code = "// 画\nswitch(n){}".encode()
        a, b = code.index(b"switch"), len(code)
        row = dict(language="Java", ruleId="switch", text=code[a:b].decode(),
                   range=dict(byteOffset=dict(start=a, end=b)))
        self.assertEqual(trial._captures([row], code), [(a, b)])
        for bad in [[row, row], [dict(row, text="x")], [dict(row, language="Go")]]:
            with self.assertRaises(ValueError):
                trial._captures(bad, code)

    def test_old_graph_checks_only_own_labels_and_keeps_branch_outcomes(self):
        java = """class Grid { void set(int n) {
          switch (n) { case 0: case 1: if (n > 0) break; default: break; }
          switch (n) { case 1: switch(n) { default: break; } break; case 2: n++; }
          switch (n) { case 1: case 2: break; }
        }}"""
        _, _, rows = _observe(java)
        a, b, nested, aliases = [s["answers"] for s in rows]
        self.assertEqual(a["graph"], trial._answer(False, True))
        self.assertEqual(a["edge"], trial._answer(False, False))
        self.assertEqual(b["graph"], trial._answer(True, False))
        self.assertEqual(nested["graph"], trial._answer(False, False))
        self.assertEqual(aliases["graph"], trial._answer(True, False))
        self.assertEqual(trial._old({"complete": False}, []), (trial._answer(), trial._answer()))

    def test_empty_alias_body_semicolon_and_trailing_label(self):
        java = """class Grid { void set(int n) {
          switch(n) { case 0: /* paint */ case 1: ; case 2: {} default: }
        }}"""
        roots, _, rows = _observe(java)
        self.assertEqual(rows[0]["empty"], [True, False, False, True])
        node, = trial._nodes(roots[0])
        groups = trial._groups(node)
        answer = _route(node, groups)
        self.assertEqual(trial._routes(answer, node, groups), trial._answer(False, False))
        answer["groups"][1]["fallsThrough"] = True
        self.assertEqual(trial._routes(answer, node, groups), trial._answer(False, True))
        for i, change in ((0, {"empty": False}), (0, {"fallsThrough": True}),
                          (1, {"labels": []}), (2, {"fallsThrough": 1}), (3, {"fallsThrough": True})):
            bad = deepcopy(answer)
            bad["groups"][i].update(change)
            self.assertEqual(trial._routes(bad, node, groups), trial._answer(False))
        wrong = deepcopy(answer)
        wrong["groups"][2]["labels"][0]["byteOffset"]["end"] += 1
        self.assertEqual(trial._routes(wrong, node, groups), trial._answer(False))

    def test_default_and_route_evidence_are_independent(self):
        roots, _, _ = _observe(_GRID)
        node = next(trial._nodes(roots[0]))
        groups = trial._groups(node)
        report = _route(node, groups)
        report["hasDefault"] = False
        report["groups"][1]["fallsThrough"] = True
        for change, expected in ((dict(defaultComplete=False), trial._answer(None, True)),
                                 (dict(hasDefault=1), trial._answer(None, True)),
                                 (dict(complete=False), trial._answer(True)),
                                 (dict(groups=[]), trial._answer(True)),
                                 (dict(line=-1), trial._answer()),
                                 (dict(byteOffset={}), trial._answer())):
            self.assertEqual(trial._routes(dict(report, **change), node, groups), expected)

    def test_projection_overlap_zero_sites_and_order(self):
        case = _case(1, 478, 5, 5, 999)
        row = trial._record(case, *_observe(_GRID))
        reverse = trial._record(case, *_observe(_GRID, reverse=True))
        self.assertEqual(trial.encode(row), trial.encode(reverse))
        self.assertEqual(trial.encode(row), trial.encode(json.loads(trial.encode(row))))
        summary = trial._summary([row], ("edge", "graph"))["graph"]
        counts = summary["inventory"]["overall"]["counts"]
        self.assertEqual((counts["invalidLines"], counts["repeats"], counts["unassigned"]), (1, 1, 1))
        self.assertEqual((counts["negativeNoAnchor"], counts["multiSite"]), (1, 2))
        self.assertEqual((counts["bothYes"], counts["emptyBeforeNext"]), (1, 1))
        direct = summary["direct"]
        metrics = direct["metrics"]["overall"]
        self.assertEqual((metrics["positives"], metrics["negatives"]), (1, 2))
        self.assertEqual((metrics["baseline"]["tp"], metrics["baseline"]["fp"]), (1, 1))
        self.assertEqual((metrics["combined"]["tp"], metrics["combined"]["tn"]), (1, 2))
        self.assertEqual(direct["counts"]["startLost"], 1)
        self.assertEqual(direct["counts"]["extentHits"], 1)
        self.assertEqual(summary["multi"]["counts"]["extentMultiHits"], 1)
        self.assertEqual(summary["multi"]["counts"]["extentHits"], 1)
        self.assertEqual(direct["counts"]["unassignedKept"], 1)
        self.assertEqual(direct["counts"]["startExtraSites"], 1)
        self.assertEqual(direct["missedPositives"], [])

    def test_unknown_retention_and_missing_anchors_are_different(self):
        row = trial._record(_case(1, 484, 3), *_observe(_GRID))
        outer = row["sites"][0]
        outer["answers"]["graph"] = trial._answer(False)
        self.assertTrue(trial._keep(outer, 484, "graph", "direct"))
        self.assertFalse(trial._keep(outer, 478, "graph", "direct"))
        self.assertTrue(trial._keep(outer, 478, "graph", "union"))
        summary = trial._summary([row], ("graph",))["graph"]
        self.assertEqual(summary["inventory"]["overall"]["counts"]["unknown"], 1)
        self.assertEqual(summary["direct"]["missedPositives"], [])
        self.assertEqual(summary["evidence"]["missedPositives"], [dict(key="1/bad", reason="removed")])
        no_anchor = trial._record(_case(2, 484, 3), *_observe(_GRID, skip=True))
        summary = trial._summary([no_anchor], ("graph",))["graph"]
        counts = summary["inventory"]["overall"]["counts"]
        self.assertEqual((counts["noAnchor"], counts["noSyntax"], counts["treeOnly"]), (1, 0, 4))
        self.assertEqual(summary["direct"]["missedPositives"], [dict(key="2/bad", reason="no-anchor")])

    def test_isolated_and_unmapped_cases_stay_in_inventory(self):
        java = "class Grid {void bad(int n) {switch(n) {default: break;}}}"
        row = trial._record(_case(2, 484), *_observe(java))
        other = SuiteCase(3, 484, (Member("CWE484_Layout__grid_01_bad.java", (1,)),))
        orphan = trial._record(other, *_observe(java))
        summary = trial._summary([row, orphan], ("graph",))["graph"]
        counts = summary["inventory"]["overall"]["counts"]
        self.assertEqual((counts["isolated"], counts["unmapped"], counts["unmarked"]), (1, 1, 1))
        self.assertEqual(summary["direct"]["metrics"]["overall"]["methods"], 1)
        self.assertEqual(summary["direct"]["metrics"]["overall"]["combined"]["fn"], 1)
        self.assertEqual(summary["direct"]["counts"]["startMiss"], 1)
