"""Retain one selection per card, comparing ordinary storage with ordered helper writes."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from evaluation.cwe.replay import engine_digest
from . import (atlas, branch_probe, call_observations as calls, helper_local_cases, stamp_effects_cases,
               native_stage_delta as record_panel, whole_panel as panel)
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "stamp_effects"
QUEUE = "argument-dependency"
MODELS = dict(role=348, extra=349, workspace=488)


def tasks(*, effects=True):
    rows = {}
    for c in stamp_effects_cases.cases():
        opt = {k: c[k] for k in ("entry", "inputMask", "outputMask")}
        opt["storage"] = c["storage"]
        if effects:
            opt["writes"] = "local"
        rows[c["id"]] = dict(c, options=opt, fact="argument_dependency")
    _check(len(rows) == len({c["source"] for c in rows.values()}) == 252, "changed or repeated sources")
    _check(Counter(c["model"] for c in rows.values()) == dict.fromkeys(MODELS, 84), "changed denominator")
    return rows


def register():
    paths = [Path(m.__file__) for m in (stamp_effects_cases, record_panel, helper_local_cases, panel, panel.question_panel,
                                        panel.metric, calls, calls.finite_positions, calls.operands_probe)]
    return dict(scripts={p.name: digest(p) for p in (Path(__file__), *paths)}, cases=atlas._hash(tasks()),
                selector=sha256(calls.SELECTOR).hexdigest(), models=MODELS)


def _witness(c, fact):
    output = [0]
    if "writes" in c["options"]:
        evidence = [w for node in fact["nodes"] for w in node.get("valueWrites", ()) if w]
        if not evidence or fact.get("writes") != "local":
            return False
        data = c["source"].encode()
        for w in evidence:
            pos = w["input"]["byteOffset"]
            if data[pos["start"]:pos["end"]] != b"xyz"[c["dependencies"][0].bit_length()-1:c["dependencies"][0].bit_length()]:
                return False
            if not w["path"] or any(not (step["call"]["file"] == step["helper"]["file"] == c["file"])
                                    for step in w["path"]):
                return False
    return (fact["inputMask"] == c["inputMask"] and fact["outputMask"] == c["outputMask"]
            and fact["storage"] == c["storage"] and len(fact["parameters"]) == 3 and len(fact["arguments"]) == 1
            and fact["dependencies"] == c["dependencies"] and len(fact["roots"]) == len(output)
            and fact["site"]["byteOffset"] == dict(start=c["start"], end=c["end"])
            and all(fact["nodes"][i]["site"] == fact["arguments"][j]
                    for i, j in zip(fact["roots"], output, strict=True)))


def score(packet):
    old = dict(hits=packet["hits"], answers=packet["before"])
    previous = panel.score(old, tasks(effects=False), MODELS, QUEUE, _witness)
    result = panel.score(packet, tasks(), MODELS, QUEUE, _witness)
    result["before"] = previous
    return result


def layer(scores):
    return _json(list(calls.layer(scores, tasks(), MODELS)))


def capture(folder):
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "calls.yml").write_bytes(calls.SELECTOR)
    initial = tasks(effects=False)
    before, times0 = panel.collect(initial, QUEUE)
    rows = tasks()
    files = calls.population(rows)
    _check(calls.population(initial) == files, "different selector input")
    packet = dict(hits=before["hits"], before=before["answers"], answers={})
    _, reached = calls.finite_positions.account(files, calls.RULES, packet["hits"])
    costs = Counter()
    for k, c in rows.items():
        if k in reached:
            packet["answers"][k] = record_panel._run(c, QUEUE, costs)
    times = dict(before=times0, effects=costs)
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
