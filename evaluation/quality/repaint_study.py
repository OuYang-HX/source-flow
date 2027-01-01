"""Preserve the same matches and hand tables before and after ordered storage joins."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring import Inspector, Request
from jstring.slot_influence import _columns
from . import (atlas, branch_probe, call_observations as calls, helper_local_cases, repaint_cases,
               native_stage_delta as runner, stage_slots_study as previous, whole_panel as panel)
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "repaint"
QUEUE = "input-influence"
MODELS = dict(signal=203, edition=207)


def tasks():
    rows = {}
    for c in repaint_cases.cases():
        opts = dict(model="arguments", mask=c["inputMask"], outputMask=c["outputMask"], storage="indexed")
        rows[c["id"]] = dict(c, argStart=c["start"], argEnd=c["end"], options=opts, fact="input_influence")
    _check(len(rows) == len({c["source"] for c in rows.values()}) == 240, "changed or repeated sources")
    _check(Counter(c["model"] for c in rows.values()) == dict.fromkeys(MODELS, 120), "changed denominator")
    return rows


def register():
    paths = [Path(m.__file__) for m in (repaint_cases, runner, previous, helper_local_cases, panel, panel.question_panel,
                                        panel.metric, calls, calls.finite_positions, calls.operands_probe)]
    return dict(scripts={p.name: digest(p) for p in (Path(__file__), *paths)}, cases=atlas._hash(tasks()),
                selector=sha256(calls.SELECTOR).hexdigest(), models=MODELS)


def collect(reuse=None):
    rows = tasks()
    files = calls.population(rows)
    times, answers = Counter(), {}
    if reuse is not None:
        observations(reuse)
        stamp = read(reuse / "checks.json")
        hits = branch_probe.load(reuse / "replies.json.gz", stamp["raw"])["hits"]
    else:
        start = perf_counter_ns()
        hits = calls.finite_positions.collect(files, calls.RULES)
        times["locate"] = perf_counter_ns() - start
    _, reached = calls.finite_positions.account(files, calls.RULES, hits)
    for k, c in rows.items():
        if k not in reached:
            continue
        reply = runner._run(c, QUEUE, times)
        table = None
        if runner._fact(reply, c["fact"])["complete"]:
            # Independently request the structural graph, then check every
            # row of the finite interpretation against the manual labels.
            start = perf_counter_ns()
            path, data = c["file"], c["source"].encode()
            opts = dict(entry=c["entry"], inputMask=c["inputMask"], outputMask=c["outputMask"],
                        storage=c["storage"], conditions="definitions")
            name = "argument_dependency"
            q = Request(path, c["start"], c["end"], name, opts)
            graph = Inspector({path:data}).decide(q).to_dict()["answer"]["facts"][name]
            _check(graph["complete"], "missing structural basis")
            cols = _columns(graph, {path:data}, c["language"], 8192)
            table = [list(cols[int(f"{i:03b}"[::-1], 2)]) for i in range(8)]
            times["audit"] += perf_counter_ns() - start
        answers[k] = dict(reply, table=table)
    return dict(hits=hits, answers=answers), dict(times)


def score(packet):
    rows = tasks()
    scan, reached = calls.finite_positions.account(calls.population(rows), calls.RULES, packet["hits"])
    _check(packet["answers"].keys() == reached, "missing decisions")

    def rate(k, c):
        regular, positive = c["group"] == "regular", c["expected"] == "changes"
        counts = Counter(inputs=1, missing=int(k not in reached))
        counts["regular" if regular else "guards"] += 1
        sent = exact = False
        actual = None
        if k in reached:
            reply = packet["answers"][k]
            f, sent, size = panel.question_panel.check_page(reply, c, QUEUE)
            counts.update(size)
            _check(f["status"] in ("solved", "exhausted", "unsupported") and
                   f["complete"] == (f["status"] == "solved") == (f["comparison"] != "unknown"),
                   "inconsistent decision")
            actual = f["comparison"]
            counts[f["status"]] += 1
            if f["complete"]:
                exact = regular and actual == c["expected"] and previous._witness(f, c, reply["table"])
            else:
                _check(reply["table"] is None, "unexpected table")
        counts.update(selected=int(sent))
        if regular:
            metric = panel.metric._matrix
            counts[metric(positive, sent)] += 1
            counts["locate_" + metric(positive, k in reached)] += 1
            counts["unknown" if actual in (None, "unknown") else "exact" if exact else "wrong"] += 1
        else:
            counts["guardFailures"] += int(actual != "unknown" or not sent)
        return counts

    return dict(scan=scan, **{m: panel.metric._summarize({k: c for k, c in rows.items() if c["model"] == m}, rate)
                              for m in MODELS})


def layer(scores):
    return _json(list(calls.layer(scores, tasks(), MODELS)))


def capture(folder, reuse=None):
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "calls.yml").write_bytes(calls.SELECTOR)
    packet, times = collect(reuse)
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
    parser.add_argument("--reuse", type=Path)
    args = parser.parse_args()
    if args.capture:
        capture(args.capture, args.reuse)
    else:
        print(json.dumps(observations(args.verify), sort_keys=True))
