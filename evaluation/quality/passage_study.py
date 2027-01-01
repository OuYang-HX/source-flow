"""Frozen C++ argument sources, plus a comparison with earlier alias panels."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from jstring import Inspector, Request
from evaluation.cwe.replay import engine_digest
from . import atlas, branch_probe, operands_study as previous, passage_cases, trellis_probe as grade
from .replay import _check
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "passage"
PANEL = "passage"
SOURCE = previous.probe
HISTORY = {
    "border": "a5237d01f851cf58dba6df92de98fd6a06711ab622512b48dc345467d4a7df3c",
    "stencil": "cfa76a0babaecad2540058d99998037715b2c15ff5386999ccdd6b4575c5fb8e",
    "charcoal": "1eaa0f80189d350ec06b5302141dd598cfe9780cc549b224aae2b5f365d8416f",
}
MODELS = dict(before=SOURCE.ALIAS, after=dict(SOURCE.ALIAS, effects="scalar-calls"))
RULE = SOURCE.selectors("charcoal")["charcoal.yml"]


def register():
    return dict(cases=atlas._hash(passage_cases.cases()), history=HISTORY, models=MODELS,
                rule=sha256(RULE).hexdigest(), scripts={p.name: digest(p) for p in
                (Path(__file__), Path(passage_cases.__file__), Path(grade.__file__), Path(SOURCE.__file__))})


def _cases(name):
    records = passage_cases.cases() if name == PANEL else SOURCE.boards(name)
    cases = {c["id"]: c for c in records}
    _check(len(cases) == len(records) == {"border": 24, "stencil": 36, "charcoal": 36, PANEL: 44}[name],
           "changed denominator")
    return cases


def _history(name):
    return branch_probe.load(previous.ROOT / (name + ".json.gz"), HISTORY[name])


def _request(c, arm):
    return Request(c["file"], c["start"], c["end"], "argument_sources", MODELS[arm])


def _view(c):
    return Inspector({c["file"]: c["source"]})


def collect(name):
    cases = _cases(name)
    previous_data = None if name == PANEL else _history(name)
    if previous_data is None:
        anchors = SOURCE.points("charcoal", list(cases.values()), os.environ.get("AST_GREP", "ast-grep"))
    else:
        anchors = previous_data["anchors"]
    answers = {}
    for key, c in cases.items():
        if SOURCE.located("charcoal", c, anchors):
            view = _view(c)
            before = (view.decide(_request(c, "before")).to_dict() if previous_data is None
                      else previous_data["answers"][key][-1])
            after = view.decide(_request(c, "after")).to_dict()
            answers[key] = dict(before=before, after=after)
    return dict(anchors=anchors, answers=answers)


def _score(c, reply):
    if reply is None:
        return dict(sent=False, outcome="missing")
    if reply["reason"] in ("invalid_input", "invalid_source"):
        return dict(sent=True, outcome="failed" if c["group"] == "protection" else "unknown")
    return grade._origin(c, reply)


def score(name, packet):
    cases = _cases(name)
    anchors, answers = packet["anchors"], packet["answers"]
    _check(anchors.keys() == cases.keys() and
           {k for k, c in cases.items() if SOURCE.located("charcoal", c, anchors)} == answers.keys(),
           "unexpected selections")
    if name in HISTORY:
        frozen = _history(name)
        _check(anchors == frozen["anchors"] and answers.keys() == frozen["answers"].keys()
               and all(v["before"] == frozen["answers"][key][-1] for key, v in answers.items()),
               "old answer or selection changed")
    count, splits = Counter(), {}
    failures = []
    for key, c in cases.items():
        row = Counter(inputs=1, candidates=len(anchors[key]), missing=int(key not in answers))
        regular = c["group"] == "regular"
        row["regular" if regular else "guards"] += 1
        record = {}
        for arm in MODELS:
            decision = answers[key][arm] if key in answers else None
            item = record[arm] = _score(c, decision)
            row[arm + "_" + item["outcome"]] += 1
            row[arm + "_selected"] += int(item["sent"])
            if regular:
                positive = c["expected"] != "literal-only"
                sent = item["sent"]
                vote = ("tp" if sent else "fn") if positive else ("fp" if sent else "tn")
                row[arm + "_" + vote] += 1
            elif item["outcome"] != "refused" or not item["sent"]:
                row[arm + "_guardFailures"] += 1
        if record["before"]["outcome"] == "exact" and record["after"]["outcome"] != "exact":
            row["regressions"] += 1
        if record["before"]["outcome"] != "exact" and record["after"]["outcome"] == "exact":
            row["gains"] += 1
        if row["regressions"] or row["after_wrong"] or row["after_guardFailures"] or row["missing"]:
            failures.append(key)
        count.update(row)
        splits.setdefault(c["split"], Counter()).update(row)
    return dict(total=count, splits=splits, failures=sorted(failures))


def capture(folder):
    folder.mkdir(parents=True, exist_ok=False)
    checks = dict(engine=engine_digest(), registration=register(), panels={})
    (folder / "calls.yml").write_bytes(RULE)
    for name in (PANEL, *HISTORY):
        packet = collect(name)
        scores = score(name, packet)
        checks["panels"][name] = dict(scores=atlas._hash(scores),
                                      raw=branch_probe.save(folder / (name + ".json.gz"), packet))
        print(name, dict(scores["total"]))
    atlas._save(folder / "checks.json", checks)


def observations(folder=ROOT):
    checks = read(folder / "checks.json")
    _check(checks["registration"] == register() and (folder / "calls.yml").read_bytes() == RULE,
           "changed study")
    data = {}
    for name in (PANEL, *HISTORY):
        info = checks["panels"][name]
        packet = branch_probe.load(folder / (name + ".json.gz"), info["raw"])
        data[name] = score(name, packet)
        _check(atlas._hash(data[name]) == info["scores"], "different grading")
    return data


def timings(path):
    """One fresh Inspector and one decision per question. Alternating order, no JSON in the loop."""
    jobs = {arm: [(c, _request(c, arm)) for c in _cases(PANEL).values()] for arm in MODELS}
    series = {arm: [] for arm in MODELS}
    reasons = {}
    for i in range(7):
        for arm in (list(MODELS) if i % 2 == 0 else list(reversed(MODELS))):
            start = perf_counter_ns()
            outcome = [_view(c).decide(request).reason.value for c, request in jobs[arm]]
            elapsed = perf_counter_ns() - start
            _check(reasons.setdefault(arm, outcome) == outcome, "unstable answers")
            if i:
                series[arm].append(elapsed)
    data = dict(engine=engine_digest(), inputs=register()["cases"], ns=series,
                medianNs={arm: median(t) for arm, t in series.items()})
    atlas._save(path, data)
    print(data["medianNs"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--capture", type=Path)
    mode.add_argument("--time", type=Path)
    mode.add_argument("--verify", type=Path, default=ROOT)
    args = cli.parse_args()
    if args.capture:
        capture(args.capture)
    elif args.time:
        timings(args.time)
    else:
        print(json.dumps(observations(args.verify), sort_keys=True))
