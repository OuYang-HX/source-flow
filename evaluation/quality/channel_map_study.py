"""Independent per-position classroom policies on one shared expression graph."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from evaluation.cwe.replay import engine_digest
from . import (atlas, branch_probe, call_observations as calls, helper_local_cases, entry_slots_cases, channel_map_cases,
               whole_panel as panel)
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "channel_map"
QUEUE = "argument-policy"
MODELS = dict(gallery=213, board=497, trace=1295)


def tasks():
    rows = {}
    for c in channel_map_cases.cases():
        opt = {k: c[k] for k in ("entry", "allow", "baseline")}
        rows[c["id"]] = dict(c, options=opt, fact="argument_policy")
    _check(len(rows) == len({c["source"] for c in rows.values()}) == 360, "changed or repeated sources")
    _check(Counter(c["model"] for c in rows.values()) == dict.fromkeys(MODELS, 120), "changed denominator")
    return rows


def register():
    paths = [Path(m.__file__) for m in (channel_map_cases, entry_slots_cases, helper_local_cases, panel, panel.question_panel,
                                        panel.metric, calls, calls.finite_positions, calls.operands_probe)]
    return dict(scripts={p.name: digest(p) for p in (Path(__file__), *paths)}, cases=atlas._hash(tasks()),
                selector=sha256(calls.SELECTOR).hexdigest(), models=MODELS)


def _witness(c, fact):
    deps = c["dependencies"]
    blocked = [n & ~allow for n, allow in zip(deps, c["allow"], strict=True)]
    sender = [n & ~first for n, first in zip(deps, c["baseline"], strict=True)]
    disputed = [v & first for v, first in zip(blocked, c["baseline"], strict=True)]
    return (fact["allow"] == c["allow"] and fact["baseline"] == c["baseline"]
            and fact["blocked"] == blocked and fact["baselineBlocked"] == sender
            and fact["disputed"] == disputed and fact["dependencies"] == deps
            and len(fact["parameters"]) == len(fact["arguments"]) == len(fact["roots"]) == 3
            and fact["site"]["byteOffset"] == dict(start=c["start"], end=c["end"])
            and all(fact["nodes"][i]["site"] == arg
                    for i, arg in zip(fact["roots"], fact["arguments"], strict=True)))


def score(packet):
    return panel.score(packet, tasks(), MODELS, QUEUE, _witness)


def layer(scores):
    return _json(list(calls.layer(scores, tasks(), MODELS)))


def capture(folder):
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "calls.yml").write_bytes(calls.SELECTOR)
    packet, times = panel.collect(tasks(), QUEUE)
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
