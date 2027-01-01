"""Conditions on displayed reply tiles. Retain separate data and guard witnesses."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from evaluation.cwe.replay import engine_digest
from . import (atlas, branch_probe, call_observations as calls, helper_local_cases, choice_slots_cases,
               whole_panel as panel)
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "choice_slots"
QUEUE = "argument-dependency"
MODELS = dict(reply=204)


def tasks():
    rows = {}
    for c in choice_slots_cases.cases():
        opt = {k: c[k] for k in ("entry", "inputMask", "outputMask")}
        opt["conditions"] = "definitions"
        rows[c["id"]] = dict(c, options=opt, fact="argument_dependency")
    _check(len(rows) == len({c["source"] for c in rows.values()}) == 120, "changed or repeated sources")
    _check(Counter(c["model"] for c in rows.values()) == dict.fromkeys(MODELS, 120), "changed denominator")
    return rows


def register():
    paths = [Path(m.__file__) for m in (choice_slots_cases, helper_local_cases, panel, panel.question_panel,
                                        panel.metric, calls, calls.finite_positions, calls.operands_probe)]
    return dict(scripts={p.name: digest(p) for p in (Path(__file__), *paths)}, cases=atlas._hash(tasks()),
                selector=sha256(calls.SELECTOR).hexdigest(), models=MODELS)


def _witness(c, fact):
    output = [j for j in range(3) if (1 << j) & c["outputMask"]]
    return (fact["inputMask"] == c["inputMask"] and fact["outputMask"] == c["outputMask"]
            and len(fact["parameters"]) == len(fact["arguments"]) == 3
            and fact["conditions"] == "definitions" and fact["conditionDependencies"] == c["dependencies"]
            and fact["valueDependencies"] == [0]
            and fact["dependencies"] == c["dependencies"] and len(fact["roots"]) == len(output)
            and fact["site"]["byteOffset"] == dict(start=c["start"], end=c["end"])
            and all(fact["nodes"][i]["site"] == fact["arguments"][j]
                    for i, j in zip(fact["roots"], output, strict=True)))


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
