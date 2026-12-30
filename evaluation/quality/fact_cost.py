"""Compare two fixed choices for a fact, on a shared single-source workload."""
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter_ns

from jstring import Inspector, Request
from .branch_cost import _check, _compact, _digest, _header, engine_digest
from .brush_cost import _PAIRS, _schedule, _summarize
from .visit_cost import _samples, _sha
from .visit_rotations import _rotate


@dataclass(frozen=True)
class Comparison:
    fact: str
    before: dict | None
    after: dict | None

    def header(self, jobs, engine):
        return dict(_header(jobs, _sha(engine), _PAIRS), protocol="single-source-fact-v1",
                    fact=self.fact, contracts=dict(before=self.before, after=self.after), answersSha256={})

    def trial(self, jobs, arm, engine):
        cold, repeat, decisions = [], [], []
        option = self.before if arm == "before" else self.after
        for job in jobs:
            name = job["file"]
            query = Request(name, job["start"], job["end"], self.fact, option)
            files = {name: job["source"]}
            start = perf_counter_ns()
            view = Inspector(files)
            first = view.decide(query)
            cold.append(perf_counter_ns() - start)
            decision = first.to_dict()
            start = perf_counter_ns()
            check = view.decide(query)
            repeat.append(perf_counter_ns() - start)
            _check(_compact(check.to_dict()) == _compact(decision), "inconsistent repeat")
            decisions.append([job["id"], decision])
            del view, first, check
        result = dict(cold=cold, repeat=repeat, answersSha256=_digest(decisions), engineSha256=engine)
        _samples(result, len(jobs))
        return result, decisions

    def measure(self, path, jobs):
        engine = engine_digest()
        packet = self.header(jobs, engine)
        initial = _compact(packet)
        answers, rows = {}, []
        for step in _schedule(len(jobs)):
            arm, offset = step["arm"], step["offset"]
            sample, values = self.trial(_rotate(jobs, offset), arm, engine)
            digest = _digest(_rotate(values, -offset))
            _check(answers.setdefault(arm, digest) == digest, "different answer")
            rows.append(dict(step, **sample))
        _check(_compact(self.header(jobs, engine_digest())) == initial, "engine, jobs or options changed")
        packet.update(answersSha256=answers, rows=rows)
        packet["checksum"] = _digest(packet)
        with Path(path).open("xb") as stream:
            stream.write(_compact(packet))
        return path

    def summarize(self, path, jobs, expected, engine, groups):
        return _summarize(path, jobs, expected, groups, self.header(jobs, engine))
