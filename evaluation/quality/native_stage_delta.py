"""Rerun the C++ indexed stratum, preserving every position and all denominators."""
import argparse
from collections import Counter
import json
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring.review import review
from jstring.review_context import context_json
from jstring.slot_influence import _columns
from . import atlas, branch_probe, native_stage_study as base
from .replay import _check
from .scaling import HERE, digest, read


ROOT = HERE / "results" / "native_stage_delta"


def registration():
    return dict(adapter=digest(Path(__file__)), original=digest(base.ROOT / "checks.json"),
                population=base.register(), language="cpp", storage="indexed")


def _seed():
    base.observations()
    checks = read(base.ROOT / "checks.json")
    frozen = branch_probe.load(base.ROOT / "replies.json.gz", checks["raw"])
    rows = {k: c for k, c in base.tasks().items() if c["language"] == "cpp" and c["storage"] == "indexed"}
    _check(len(rows) == 24 and rows.keys() <= frozen["answers"].keys(), "changed eligible stratum")
    return frozen, rows


def _run(row, queue, times):
    p, a, b = row["file"], row["start"], row["end"]
    data = row["source"].encode()
    hit = dict(file=p, ruleId=base.calls.label(row), text=data[a:b].decode(),
               range=dict(byteOffset=dict(start=a, end=b)))
    begin = perf_counter_ns()
    report = review(None, {p:data}, [hit], whole_match=True, facts=row["fact"],
                    contract=row["options"], include_values=queue == base.QUEUE)
    middle = perf_counter_ns()
    plain = context_json(report)
    filtered = context_json(report, queue=queue)
    times["review"] += middle - begin
    times["encode"] += perf_counter_ns() - middle
    return dict(report=report, plain=len(plain), size=len(filtered), queue=json.loads(filtered)["queue"])


def _fact(row, fact):
    return row["report"]["items"][0]["after"]["facts"][fact]


def compare(frozen, rows, changes):
    _check(changes.keys() == {"graphs", "answers"} and all(r.keys() == rows.keys() for r in changes.values()),
           "expected the entire affected stratum")
    combined = dict(frozen, **{name: {**frozen[name], **r} for name, r in changes.items()})
    results = {}
    for label, packet in (("before", frozen), ("after", combined)):
        scores = base.score(packet)
        total = sum((scores[m]["total"] for m in base.MODELS), Counter())
        subset = sum((g for m in base.MODELS if m.endswith("_indexed")
                      for g in scores[m]["cells"]["cpp"].values()), Counter())
        results[label] = dict(total=total, affected=subset)
    transitions = Counter()
    for key, row in rows.items():
        old, new = (_fact(p["answers"][key], row["fact"])["comparison"] for p in (frozen, changes))
        transitions[old+"-"+new] += 1
    return dict(**results, transitions=transitions, reused=len(frozen["answers"])-len(rows))


def capture(folder):
    frozen, rows = _seed()
    changes = dict(graphs={}, answers={})
    costs = dict(finite=Counter(), structural=Counter())
    direct = base.structural(rows)
    for key, c in rows.items():
        g = _run(direct[key], "argument-dependency", costs["structural"])
        answer = _run(c, base.QUEUE, costs["finite"])
        graph = _fact(g, "argument_dependency")
        answer["table"] = None
        if _fact(answer, c["fact"])["complete"] and graph["complete"]:
            cols = _columns(graph, {c["file"]: c["source"].encode()}, c["language"], 8192)
            answer["table"] = [list(cols[int(f"{i:03b}"[::-1], 2)]) for i in range(8)]
        changes["graphs"][key] = g
        changes["answers"][key] = answer
    scores = compare(frozen, rows, changes)
    folder.mkdir(parents=True, exist_ok=False)
    atlas._save(folder / "checks.json", dict(engine=engine_digest(), registration=registration(), timesNs=costs,
                raw=branch_probe.save(folder / "changes.json.gz", changes), scores=atlas._hash(scores)))


def observations(folder=ROOT):
    checks = read(folder / "checks.json")
    _check(checks["registration"] == registration(), "changed inputs")
    result = compare(*_seed(), branch_probe.load(folder / "changes.json.gz", checks["raw"]))
    _check(atlas._hash(result) == checks["scores"], "changed scoring")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path)
    parser.add_argument("--verify", type=Path, default=ROOT)
    args = parser.parse_args()
    if args.capture:
        capture(args.capture)
    else:
        print(json.dumps(observations(args.verify), sort_keys=True))
