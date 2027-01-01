"""One set of coordinates, two explicitly different questions about its endpoints."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from evaluation.cwe.replay import engine_digest
from . import (argument_panel as panel, atlas, branch_probe, helper_local_cases, linear_cases,
               measure_study as metric)
from .replay import _check, _json
from .scaling import HERE, read, digest

ROOT = HERE / "results" / "linear"
QUEUE = "argument-bounds"
BASE = dict(panel.source.MODES["arithmetic"], returns="locals")


def cases():
    rows = {c["id"]: c for c in linear_cases.cases()}
    _check(len(rows) == 200, "changed denominator")
    return rows


def contract(c):
    x, y = c["parameter"]
    a, b = c["allowed"]
    return dict(BASE, minParameter=x, maxParameter=y, minAllowed=a, maxAllowed=b)


def register():
    paths = [Path(m.__file__) for m in (linear_cases, helper_local_cases, panel, metric, panel.PROBE)]
    return dict(scripts={p.name: digest(p) for p in (Path(__file__), *paths)},
                cases=atlas._hash(cases()), selector=sha256(panel.RULE).hexdigest(), baseline=BASE)


def excess(position, limits):
    return max(0, limits[0] - position[0], position[1] - limits[1])


def score(packet):
    rows = cases()
    answers = panel.verified(rows, packet, QUEUE)

    def rate(k, c, specific):
        regular = c["group"] == "regular"
        a = Counter(inputs=1, positions=len(packet["anchors"][k]), missing=int(k not in answers))
        a["regular" if regular else "guards"] += 1
        actual = None
        sent = False
        if k in answers:
            fact, sent, plain, filtered = answers[k]
            if not specific:
                a.update(plainBytes=plain, queueBytes=filtered)
            b = fact["integerBounds"]
            _check(b["parameter"] == c["parameter"] and b["allowed"] == c["allowed"], "different question")
            if fact["complete"]:
                _check(b["relation"] != "unknown", "inconsistent range result")
                actual = [b["minimum"], b["maximum"]]
                _check(all(type(v) is int for v in actual) and actual[0] <= actual[1] and b["callerCases"] >= 1
                       and bool(excess(actual, c["allowed"])) == sent, "inconsistent range decision")
                if specific:
                    sent = excess(actual, c["allowed"]) == 1
            else:
                _check(sent and b["relation"] == "unknown" and not fact["nodes"]
                       and "minimum" not in b and "maximum" not in b, "partial answer")
        if regular:
            diff = excess(c["expected"], c["allowed"])
            needed = diff == 1 if specific else diff > 0
            a[metric._matrix(needed, sent)] += 1
            a["locator_" + metric._matrix(needed, k in answers)] += 1
            a["exact" if actual == c["expected"] else "unknown" if actual is None else "wrong"] += 1
        else:
            a["guardFailures"] += int(not sent or actual is not None)
        a["selected"] += int(sent)
        return a

    return {name: metric._summarize(rows, lambda k, c: rate(k, c, special))
            for name, special in (("allowed", False), ("oneStep", True))}


def layer(scores):
    rows = {k: dict(v, contract=contract(v)) for k, v in cases().items()}
    general = panel.layer_cells(scores["allowed"], 687, rows,
                                lambda lang: "open" if lang in ("c", "cpp") else "fact")
    boundary = panel.layer_cells(scores["oneStep"], 193, rows, lambda lang: "pair")
    return _json([*general, *boundary])


def capture(folder):
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "arguments.yml").write_bytes(panel.RULE)
    packet, times = panel.collect(cases(), lambda _: BASE, contract, QUEUE)
    scores = score(packet)
    checks = dict(engine=engine_digest(), registration=register(), timesNs=times, scores=atlas._hash(scores),
                  raw=branch_probe.save(folder / "replies.json.gz", packet))
    atlas._save(folder / "checks.json", checks)
    (folder / "layer.json").write_bytes(layer(scores))
    print(dict(scores["allowed"]["total"]))


def observations(folder=ROOT):
    checks = read(folder / "checks.json")
    _check(checks["registration"] == register() and (folder / "arguments.yml").read_bytes() == panel.RULE,
           "changed questions or locator")
    packet = branch_probe.load(folder / "replies.json.gz", checks["raw"])
    scores = score(packet)
    _check(atlas._hash(scores) == checks["scores"] and layer(scores) == (folder / "layer.json").read_bytes(),
           "changed scoring")
    return scores


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--capture", type=Path)
    cli.add_argument("--verify", type=Path, default=ROOT)
    args = cli.parse_args()
    if args.capture:
        capture(args.capture)
    else:
        print(json.dumps(observations(args.verify), sort_keys=True))
