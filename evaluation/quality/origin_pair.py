"""Capture one immutable selector pass and compare two separate engine revisions."""
from collections import Counter
import json
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring.review_context import context_json

from . import argument_selector, atlas, branch_probe, question_panel as panel
from .origin_trial import OriginTrial, QUEUE
from .replay import _check
from .scaling import digest, read


class OriginPair(OriginTrial):
    def register(self):
        info = super().register()
        info["scripts"]["origin_pair.py"] = digest(Path(__file__))
        return info

    def _side(self, hits, mode, times):
        rows = self.tasks()
        _, reached = panel.account(rows, hits)
        answers = {}
        for key, c in rows.items():
            if key not in reached:
                continue
            start = perf_counter_ns()
            report = panel._review(dict(c, options=self.modes[mode]), panel.position(c))
            mid = perf_counter_ns()
            page = context_json(report, queue=QUEUE)
            times[mode + "Page"] += perf_counter_ns() - mid
            times[mode] += mid - start
            answers[key] = dict(report=report, plain=len(context_json(report)),
                                size=len(page), queue=json.loads(page)["queue"])
        return answers

    def before(self, folder):
        rows, meta = self.tasks(), self.register()
        start = perf_counter_ns()
        hits = argument_selector.locate(rows, panel.selector(rows))
        times = Counter(locate=perf_counter_ns() - start)
        packet = dict(hits=hits, answers=self._side(hits, "old", times))
        folder.mkdir(parents=True, exist_ok=False)
        atlas._save(folder/"before.json", dict(registration=meta, engine=engine_digest(), timesNs=times,
                    raw=branch_probe.save(folder/"prior.json.gz", packet)))

    def after(self, prior, folder):
        meta = read(prior/"before.json")
        engine = engine_digest()
        _check(meta["engine"] != engine and meta["registration"] == self.register(), "different experiment")
        earlier = branch_probe.load(prior/"prior.json.gz", meta["raw"])
        times = Counter(meta["timesNs"])
        new = self._side(earlier["hits"], "new", times)
        _check(new.keys() == earlier["answers"].keys(), "different selections")
        packet = dict(hits=earlier["hits"], answers={k: dict(old=v, new=new[k])
                                                    for k,v in earlier["answers"].items()})
        scores = self.score(packet)
        folder.mkdir(parents=True, exist_ok=False)
        (folder/"calls.yml").write_bytes(panel.selector(self.tasks()))
        atlas._save(folder/"checks.json", dict(registration=meta["registration"], prior=meta["engine"],
                    priorRaw=meta["raw"], engine=engine, timesNs=times, scores=atlas._hash(scores),
                    raw=branch_probe.save(folder/"replies.json.gz", packet)))

    def observations(self, folder=None):
        folder = folder or self.root
        meta = read(folder/"checks.json")
        packet = branch_probe.load(folder/"replies.json.gz", meta["raw"])
        earlier = dict(hits=packet["hits"], answers={k:a["old"] for k,a in packet["answers"].items()})
        _check(meta["prior"] != meta["engine"] and meta["priorRaw"] == atlas._hash(earlier),
               "changed baseline")
        return super().observations(folder)
