"""Joint drawing coordinates. One locator run, then full reports with margins for scoring."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring.review import review
from jstring.review_context import context_json
from . import (atlas, branch_probe, call_observations as calls, helper_local_cases, joint_cases,
               whole_panel as panel)
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "joint"
QUEUE = "argument-relation"
MODELS = dict(index=118, window=805, storage=131)


def tasks():
    rows = {}
    for c in joint_cases.cases():
        opt = dict(model=c["model"], minParameter=1, maxParameter=6)
        if c["model"] == "storage":
            opt.update(unit=3, extra=2)
        rows[c["id"]] = dict(c, options=opt, fact="argument_relation")
    _check(len(rows) == len({c["source"] for c in rows.values()}) == 360, "changed or repeated sources")
    _check(Counter(c["model"] for c in rows.values()) == dict.fromkeys(MODELS, 120), "changed denominator")
    return rows


def register():
    paths = [Path(m.__file__) for m in (joint_cases, helper_local_cases, panel, panel.question_panel,
                                        panel.metric, calls, calls.finite_positions, calls.operands_probe)]
    return dict(scripts={p.name: digest(p) for p in (Path(__file__), *paths)}, cases=atlas._hash(tasks()),
                selector=sha256(calls.SELECTOR).hexdigest(), models=MODELS)


def collect(rows, question):
    files = calls.population(rows)
    start = perf_counter_ns()
    hits = calls.finite_positions.collect(files, calls.RULES)
    times = Counter(locate=perf_counter_ns()-start)
    _, reached = calls.finite_positions.account(files, calls.RULES, hits)
    answers = {}
    for key, c in rows.items():
        if key not in reached:
            continue
        a, b, path = c["start"], c["end"], c["file"]
        raw = c["source"].encode()
        record = dict(file=path, ruleId=calls.label(c), text=raw[a:b].decode(),
                      range=dict(byteOffset=dict(start=a, end=b)))
        start = perf_counter_ns()
        report = review(None, {path: raw}, [record], facts=c["fact"], whole_match=True,
                        contract=c["options"], include_values=True)
        first = perf_counter_ns()
        plain = context_json(report)
        second = perf_counter_ns()
        filtered = context_json(report, queue=question)
        last = perf_counter_ns()
        times.update(review=first-start, plain=second-first, queue=last-second)
        answers[key] = dict(report=report, plain=len(plain), size=len(filtered), queue=json.loads(filtered)["queue"])
    return dict(hits=hits, answers=answers), dict(times)


def _witness(c, fact):
    num = fact["numeric"]
    expected = 3 if c["model"] == "window" else 2
    return (fact["model"] == c["model"] and num["parameter"] == [1, 6]
            and num["independentMinimum"] <= num["minimumMargin"] == c["margin"]
            and len(fact["roots"]) == len(num["ranges"]) == expected
            and fact["site"]["byteOffset"] == dict(start=c["start"], end=c["end"])
            and len(fact["tests"]) == fact["callerCases"] > 0
            and all(len(t) == expected + 1 for t in fact["tests"])
            and all(all(t) for t in fact["tests"]) == (c["margin"] >= 0))


def score(packet):
    rows = tasks()
    result = panel.score(packet, rows, MODELS, QUEUE, _witness)
    retained = Counter()
    for k, c in rows.items():
        if k not in packet["answers"] or c["expected"] != "absent":
            continue
        report = packet["answers"][k]["report"]
        f = report["items"][0]["after"]["facts"][c["fact"]]
        if f["complete"] and f["numeric"]["independentMinimum"] < 0 <= f["numeric"]["minimumMargin"]:
            retained[c["model"]] += 1
    result["independentWouldRetain"] = retained
    return result


def layer(scores):
    return _json(list(calls.layer(scores, tasks(), MODELS)))


def capture(folder):
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "calls.yml").write_bytes(calls.SELECTOR)
    packet, times = collect(tasks(), QUEUE)
    scores = score(packet)
    atlas._save(folder / "checks.json", dict(engine=engine_digest(), registration=register(), timesNs=times,
                raw=branch_probe.save(folder / "replies.json.gz", packet), scores=atlas._hash(scores)))
    (folder / "layer.json").write_bytes(layer(scores))
    for model in MODELS:
        print(model, dict(scores[model]["total"]))


def observations(folder=ROOT):
    checks = read(folder / "checks.json")
    _check(register() == checks["registration"] and (folder / "calls.yml").read_bytes() == calls.SELECTOR,
           "different contracts or rules")
    packet = branch_probe.load(folder / "replies.json.gz", checks["raw"])
    scores = score(packet)
    _check(atlas._hash(scores) == checks["scores"] and (folder / "layer.json").read_bytes() == layer(scores),
           "changed grading")
    return scores


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path)
    parser.add_argument("--verify", type=Path, default=ROOT)
    args = parser.parse_args()
    if args.capture:
        capture(args.capture)
    else:
        print(json.dumps(observations(args.verify), sort_keys=True))
