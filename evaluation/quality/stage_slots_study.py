"""One location pass, two independent queues, exact integer-bit response tables."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring.review import review
from jstring.review_context import context_json
from jstring.slot_influence import _columns
from . import (atlas, branch_probe, call_observations as calls, helper_local_cases, stage_slots_cases,
               whole_panel as panel)
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "stage_slots"
QUEUE = "input-influence"
MODELS = dict(motion=205, steps=206)


def tasks():
    rows = {}
    for c in stage_slots_cases.cases():
        opts = dict(model="arguments", mask=c["inputMask"], outputMask=c["outputMask"], storage="indexed")
        rows[c["id"]] = dict(c, argStart=c["start"], argEnd=c["end"], options=opts, fact="input_influence")
    _check(len(rows) == len({c["source"] for c in rows.values()}) == 168, "changed or repeated sources")
    _check(Counter(c["model"] for c in rows.values()) == dict.fromkeys(MODELS, 84), "changed denominator")
    return rows


def structural(rows):
    return {k: dict(c, options=dict(entry=c["entry"], inputMask=c["inputMask"], outputMask=c["outputMask"],
                                   storage="indexed", conditions="definitions"), fact="argument_dependency")
            for k, c in rows.items()}


def register():
    paths = [Path(m.__file__) for m in (stage_slots_cases, helper_local_cases, panel, panel.question_panel,
                                        panel.metric, calls, calls.finite_positions, calls.operands_probe)]
    return dict(scripts={p.name: digest(p) for p in (Path(__file__), *paths)}, cases=atlas._hash(tasks()),
                selector=sha256(calls.SELECTOR).hexdigest(), models=MODELS)


def collect():
    rows = tasks()
    raw, structural_times = panel.collect(structural(rows), "argument-dependency")
    answers = {}
    times = Counter()
    for k, saved in raw["answers"].items():
        c = rows[k]
        path, a, b = c["file"], c["start"], c["end"]
        src = c["source"].encode()
        point = dict(file=path, ruleId=calls.label(c), text=src[a:b].decode(), range=dict(byteOffset=dict(start=a, end=b)))
        begin = perf_counter_ns()
        report = review(None, {path: src}, [point], whole_match=True, facts=c["fact"],
                        contract=c["options"], include_values=True)
        first = perf_counter_ns()
        plain = context_json(report)
        second = perf_counter_ns()
        filtered = context_json(report, queue=QUEUE)
        times.update(review=first-begin, plain=second-first, queue=perf_counter_ns()-second)
        table = None
        graph = saved["report"]["items"][0]["after"]["facts"]["argument_dependency"]
        if report["items"][0]["after"]["facts"][c["fact"]]["complete"] and graph["complete"]:
            cols = _columns(graph, {path: src}, c["language"], 8192)
            # Convert first-coordinate-fastest internal rows to public witness order.
            table = [list(cols[int(f"{i:03b}"[::-1], 2)]) for i in range(8)]
        answers[k] = dict(report=report, table=table, plain=len(plain), size=len(filtered),
                          queue=json.loads(filtered)["queue"])
    return dict(hits=raw["hits"], graphs=raw["answers"], answers=answers), dict(structural=structural_times, finite=times)


def _witness(f, c, table):
    if (table != c["table"] or f["rows"] != f["reached"] or f["rows"] != 8
            or f["selected"] != [0] or f["changesReach"] or f["reachWitness"] is not None
            or f["outputMask"] != c["outputMask"] or f["domain"] != "binary-integers"):
        return False
    if c["expected"] == "stable":
        return f["changeWitness"] is None and not f["changesValue"]
    a, b = f["changeWitness"]
    return f["changesValue"] and 0 <= a < 8 and 0 <= b < 8 and a ^ b == 4 and table[a] != table[b]


def score(packet):
    rows = tasks()
    old = structural(rows)
    scan, reached = calls.finite_positions.account(calls.population(rows), calls.RULES, packet["hits"])
    _check(packet["answers"].keys() == packet["graphs"].keys() == reached, "missing decisions")

    def rate(k, c):
        regular, positive = c["group"] == "regular", c["expected"] == "changes"
        counts = Counter(inputs=1, missing=int(k not in reached))
        counts["regular" if regular else "guards"] += 1
        sent = retained = exact = False
        actual = None
        if k in reached:
            graph, retained, _ = panel.question_panel.check_page(packet["graphs"][k], old[k], "argument-dependency")
            reply = packet["answers"][k]
            f, sent, size = panel.question_panel.check_page(reply, c, QUEUE)
            counts.update(size)
            for r in (graph, f):
                _check(r["status"] in ("solved", "exhausted", "unsupported") and
                       r["complete"] == (r["status"] == "solved") == (r["comparison"] != "unknown"),
                       "inconsistent decision")
            actual = f["comparison"]
            counts[f["status"]] += 1
            if f["complete"]:
                exact = regular and actual == c["expected"] and _witness(f, c, reply["table"])
            if graph["complete"]:
                counts["structuralExact" if graph["dependencies"] == c["dependencies"] else "structuralWrong"] += 1
        counts.update(selected=int(sent), structuralSelected=int(retained))
        if regular:
            metric = panel.metric._matrix
            counts[metric(positive, sent)] += 1
            counts["structural_" + metric(positive, retained)] += 1
            counts["locate_" + metric(positive, k in reached)] += 1
            counts["unknown" if actual in (None, "unknown") else "exact" if exact else "wrong"] += 1
        else:
            counts["guardFailures"] += int(actual != "unknown" or not sent or not retained)
        return counts

    return dict(scan=scan, **{m: panel.metric._summarize({k: c for k, c in rows.items() if c["model"] == m}, rate)
                              for m in MODELS})


def layer(scores):
    return _json(list(calls.layer(scores, tasks(), MODELS)))


def capture(folder):
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "calls.yml").write_bytes(calls.SELECTOR)
    packet, times = collect()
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
