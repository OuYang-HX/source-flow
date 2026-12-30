"""Scoring invariants use independent, inert fragments instead of the registered population."""
import unittest
from unittest.mock import patch

from evaluation.quality import paired_catalog, paired_cost, paired_questions as questions
from evaluation.quality import paired_study as study, ports_probe, swatches_probe


class PairedQuestions(unittest.TestCase):
    def test_exact_does_not_mean_not_pending(self):
        def row(prior, current, positive, sent, *, group="regular"):
            return dict(group=group, positive=positive,
                        before=dict(outcome=prior, sent=True), after=dict(outcome=current, sent=sent))

        report = questions.summary([
            row("unknown", "exact", True, True),
            row("unknown", "exact", False, False),
            row("exact", "unpaired", True, True),
            row("wrong", "missed", True, False),
            row("refused", "failed", False, True, group="protection"),
        ])
        new = report["after"]
        self.assertEqual((new["exact"], new["missed"], new["unpaired"]), (2, 1, 1))
        self.assertEqual((new["TP"], new["TN"], new["FP"], new["FN"]), (2, 1, 0, 1))
        self.assertEqual((new["pending"], new["guardFailures"], report["regressions"]), (2, 1, 2))

    def test_unchanged_partitions_can_hide_changes(self):
        c = dict(inputs=3, oldValues=["a", "b", None, "a", "x", None, None, None],
                 newValues=["b", "a", "a", None, "x", None, None, None], expected="changed")
        self.assertEqual(swatches_probe._oracle(c),
                         dict(complete=True, status="solved", comparison="changed", inputs=8,
                              same=[4], changed=[0, 1], added=[2], removed=[3], excluded=[5, 6, 7]))

    def test_no_credit_for_one_failed_guard_or_a_missing_split(self):
        rows = []
        for i in range(22):
            outcome = "refused" if i >= 18 else "exact"
            answer = dict(outcome=outcome, sent=i % 3 != 0)
            rows.append(dict(model="support", language="python", group="regular" if i < 18 else "protection",
                             split="heldout" if i < 9 else "calibration", positive=i % 3 != 0,
                             before=answer, after=answer))
        result, = ports_probe.project(dict(records=rows))
        self.assertEqual((result["cwe"], result["positive"], result["negative"]), (1104, 6, 3))
        self.assertEqual(ports_probe.project(dict(records=rows[1:])), [])
        rows[-1]["after"] = dict(outcome="failed", sent=True)
        self.assertEqual(ports_probe.project(dict(records=rows)), [])

    def test_component_roles_do_not_enter_the_query(self):
        job = dict(id="one", sources={"a.py": ""}, caller=["a.py", 0, 1],
                   targets=[["a.py", 2, 3], ["a.py", 4, 5]], model="support", rows=[[0], []])
        query = ports_probe._job(job)
        self.assertEqual(set(query), {"id", "sources", "caller", "targets"})
        multi, = ports_probe._queries(query, "after")
        self.assertEqual(set(multi), {"kind", "version", "caller", "targets"})
        self.assertEqual(len(ports_probe._queries(query, "before")), 2)
        self.assertEqual(paired_catalog._location(1103, "java"), paired_catalog._location(1104, "java"))
        with self.assertRaises(ValueError):
            paired_catalog._location(1103, "js")

    def test_identifier_pack_uses_only_loaded_grammars(self):
        from evaluation.quality import axis_probe
        samples = [dict(id=k, language=k, source="") for k in ("go", "java")]
        with patch("evaluation.quality.finite_positions.collect",
                   side_effect=lambda files, rules: {f: [] for f in files}) as collect:
            self.assertEqual(questions.identifiers(samples, "tool"), {"go": [], "java": []})
        rules = collect.call_args.args[1]
        self.assertEqual(rules, {k: axis_probe.RULES[k] for k in ("read-go", "read-java")})

    def test_timing_preserves_every_single_target_answer(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        job = dict(id="one", sources={"a.py": "def go(): pass"}, caller=["a.py", 0, 14],
                   targets=[["a.py", 1, 2], ["a.py", 3, 4]])
        timer = ports_probe.TIMER
        cost = ports_probe.cost
        engine = "a" * 64
        values = {"before": {"one": [{"answer": 1}, {"answer": 2}]}, "after": {"one": [{"answer": 3}]}}
        data = timer.header([job], engine)
        sums = {k: cost._digest([["one", v["one"]]]) for k, v in values.items()}
        data.update(answersSha256=sums, rows=[
            dict(s, cold=[7], repeat=[2], answersSha256=sums[s["arm"]], engineSha256=engine)
            for s in cost._schedule(1)])
        data["checksum"] = cost._digest(data)
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.json"
            path.write_bytes(cost._compact(data))
            result = timer.summarize(path, [job], values, engine, {"sub": ["one"]})
            self.assertEqual(result["groups"]["sub"]["cold"]["medianAfterNs"], 7)
            values["before"]["one"].reverse()
            with self.assertRaisesRegex(ValueError, "header"):
                timer.summarize(path, [job], values, engine, {})
            values["before"]["one"].pop()
            with self.assertRaisesRegex(ValueError, "incomplete"):
                timer.summarize(path, [job], values, engine, {})

    def test_explicit_studies_only(self):
        self.assertTrue(set(study.STUDIES).isdisjoint(paired_cost.SHARED))
        for key in study.STUDIES:
            probe = study.probe(key)
            self.assertTrue(all(callable(getattr(probe, n)) for n in ("capture", "score", "workload", "legacy")))
        with self.assertRaises(ValueError):
            study.probe("unregistered")
