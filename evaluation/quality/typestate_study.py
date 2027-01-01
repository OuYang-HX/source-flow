"""Validate independently labelled workflow and representation transitions on opaque identities."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from evaluation.cwe.replay import engine_digest
from . import (atlas, branch_probe, call_observations as calls, helper_local_cases, handle_cases,
               studio_steps_cases, pigment_types_cases,
               whole_panel as panel)
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "typestate"
QUEUE = "handle-state"
MODELS = dict(gate=408, stages=841, spec=573, kind=843, convert=704, variant=351)


def tasks():
    rows = {}
    for module in (studio_steps_cases, pigment_types_cases):
        for c in module.cases():
            rows[c["id"]] = dict(c, fact="handle_state")
    _check(len(rows) == len({c["source"] for c in rows.values()}) == 720, "changed or repeated sources")
    _check(Counter(c["model"] for c in rows.values()) == dict.fromkeys(MODELS, 120), "changed denominator")
    return rows


def register():
    paths = [Path(m.__file__) for m in (studio_steps_cases, pigment_types_cases, handle_cases,
                                        helper_local_cases, panel, panel.question_panel,
                                        panel.metric, calls, calls.finite_positions, calls.operands_probe)]
    return dict(scripts={p.name: digest(p) for p in (Path(__file__), *paths)}, cases=atlas._hash(tasks()),
                selector=sha256(calls.SELECTOR).hexdigest(), models=MODELS)


def _witness(c, fact):
    options = c["options"]
    names = sorted(options["transitions"])
    table = [options["transitions"][name] for name in names]
    machine = dict(allowed=options["allowed"], second="otherAcquire" in options, transitions=table)
    raw = c["source"].encode()
    if (fact["machine"] != machine or fact["selectedState"] != c["state"] or
            fact["events"][-1]["sites"][0]["byteOffset"] != dict(start=c["start"], end=c["end"])):
        return False
    states, path = {}, []
    for i, event in enumerate(fact["events"]):
        for location in event["sites"]:
            a, b = (location["byteOffset"][k] for k in ("start", "end"))
            if not 0 <= a < b <= len(raw) or raw[:a].count(b"\n") + 1 != location["line"]:
                return False
        role, idx = event["role"], event["handle"]
        if role in ("bind", "lost"):
            continue
        name = raw[a:b].decode().partition("(")[0]
        if role == "transition":
            n = names.index(name)
            if event["operation"] != n or idx not in states:
                return False
            states[idx] = options["transitions"][name][states[idx]]
        elif name != options.get(role):
            return False
        elif role in ("acquire", "otherAcquire"):
            if idx in states:
                return False
            states[idx] = int(role == "otherAcquire")
        else:
            continue
        if idx == fact["selectedHandle"]:
            path.append([i, states[idx]])
    return path == fact["history"] and path[-1][1] == c["state"] and fact["witnessEvent"] == path[-1][0]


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
