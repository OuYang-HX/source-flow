"""Reuse verified byte ranges for a different engine on the same whole-record panel."""
from collections import Counter
import json
from time import perf_counter_ns

from jstring.review import review
from jstring.review_context import context_json
from . import branch_probe, finite_positions as positions
from .replay import _check
from .scaling import read


def collect(rows, files, rules, queue, *, reuse=None):
    """One exact requested selection per input. Never reuse across changed locators or inputs."""
    by_key = {key: targets[0][0] for key, _, targets in files.values() if len(targets) == 1}
    _check(len(by_key) == len(files) and by_key.keys() == rows.keys(), "require one labelled range per input")
    for k, source, targets in files.values():
        row = rows[k]
        _check(source == row["source"] and targets == [[by_key[k], row["start"], row["end"]]]
               and by_key[k] in rules, "changed source or marked range")
    times = Counter()
    if reuse is not None:
        # Only registered modules with digest-checked observations can supply old hits.
        study, build_population = reuse
        study.observations()
        _check(rows == study.tasks() and files == build_population(study.tasks()) and rules == study.RULES
               and study.QUEUE == queue, "cannot reuse a different panel")
        manifest = read(study.ROOT / "checks.json")
        hits = branch_probe.load(study.ROOT / "replies.json.gz", manifest["raw"])["hits"]
    else:
        start = perf_counter_ns()
        hits = positions.collect(files, rules)
        times["locate"] = perf_counter_ns()-start
    _, reached = positions.account(files, rules, hits)
    answers = {}
    for k, c in rows.items():
        if k not in reached:
            continue
        path, a, b = c["file"], c["start"], c["end"]
        src = c["source"].encode()
        point = dict(file=path, ruleId=by_key[k], text=src[a:b].decode(), range=dict(byteOffset=dict(start=a, end=b)))
        start = perf_counter_ns()
        report = review(None, {path: src}, [point], whole_match=True, facts=c["fact"], contract=c["options"])
        first = perf_counter_ns()
        plain = context_json(report)
        second = perf_counter_ns()
        filtered = context_json(report, queue=queue)
        times.update(review=first-start, plain=second-first, queue=perf_counter_ns()-second)
        answers[k] = dict(report=report, plain=len(plain), size=len(filtered), queue=json.loads(filtered)["queue"])
    return dict(hits=hits, answers=answers), dict(times)
