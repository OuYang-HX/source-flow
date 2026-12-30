"""Offline checks only. No Inspector, locator process or timing needed."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from evaluation.quality import call_costs as cost


class CallCosts(unittest.TestCase):
    def test_independent(self):
        site = dict(complete=True, minCount="0", maxCount="1")
        self.assertEqual(cost.independent([site, site], 1),
                         dict(complete=True, minCount="0", maxCount="2",
                              comparison="crosses-limit"))
        self.assertFalse(cost.independent([site, dict(complete=False)], 1)["complete"])

    def test_replay(self):
        groups = cost.panel()
        answers = {arm: [] for arm in cost.ARMS}
        for row, hit in groups["all"]:
            unknown = dict(complete=False, comparison="unknown", reasons=["fixture"])
            answers["call_totals"].append(unknown)
            sites = [dict(byteOffset=s, complete=False) for s in hit["sites"]]
            answers["invocations"].append(dict(sites=sites, total=cost.independent(sites, 1)))
        selections = cost.p.read(cost.p.OUT / "selection.jsonl")
        run = dict(panel=cost.digest(groups["all"]), selection=cost.digest(selections),
                   python="fixture", system="fixture", version="fixture",
                   answers=answers, locatorNs=123)
        hashes = {(name, arm): cost.digest([a for a, (r, _) in zip(data, groups["all"])
                                            if name == "all" or r["language"] == name])
                  for name in groups for arm, data in answers.items()}
        samples = [dict(group=name, pair=i, arm=arm, digest=hashes[name, arm],
                        setupNs=100 if i < 0 else 1, queryNs=3)
                   for name, i, arm in cost.schedule()]
        with TemporaryDirectory(dir=".") as tmp:
            folder = Path(tmp)
            (folder / "run.json").write_text(json.dumps(run))
            path = folder / "samples.jsonl"
            path.write_text(cost.p.lines(samples))
            result = cost.summarize(folder)
            self.assertEqual(result["groups"]["java"]["call_totals"]["unanswered"], 24)
            self.assertEqual(result["groups"]["all"]["invocations"]["medianCombinedNs"], 4)
            for change in (dict(digest="wrong"), dict(pair=2), dict(queryNs=0)):
                path.write_text(cost.p.lines([samples[0] | change, *samples[1:]]))
                with self.assertRaises(ValueError):
                    cost.summarize(folder)
            path.write_text(cost.p.lines(samples[:-1]))
            with self.assertRaises(ValueError):
                cost.summarize(folder)
