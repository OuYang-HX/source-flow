"""Grade selected mutable storage hand-offs independently of the identity solver."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from evaluation.cwe.replay import engine_digest
from . import (atlas, branch_probe, call_observations as calls, helper_local_cases,
               shared_paints, record_panel, site_panel as panel)
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "shared_paints"
QUEUE = "object-sharing"
MODELS = {"argument": 374, "return": 375}


def tasks():
    rows = {}
    for c in shared_paints.cases():
        options = dict(origin="palette", selection=c["model"])
        if c["model"] == "argument":
            options["argument"] = 0
        rows[c["id"]] = dict(c, fact="object_sharing", options=options)
    _check(len(rows) == len({(c["file"], c["source"]) for c in rows.values()}) == 168, "changed sources")
    _check(Counter(c["model"] for c in rows.values()) == dict.fromkeys(MODELS, 84), "changed denominator")
    return rows


def groups():
    rows = tasks()
    for model in MODELS:
        part = {k: c for k, c in rows.items() if c["model"] == model}
        exts = {c["file"].rsplit(".", 1)[1] for c in part.values()}
        rules = {model+"-"+x: calls.RULES["call-"+x] if model == "argument" else "return_statement"
                 for x in sorted(exts)}
        yield model, part, panel.population(part, model), rules


def register():
    modules = (shared_paints, helper_local_cases, calls, record_panel, panel,
               panel.question_panel, panel.metric, panel.finite_positions)
    paths = [Path(m.__file__) for m in modules]
    return dict(scripts={p.name: digest(p) for p in (Path(__file__), *paths)}, cases=atlas._hash(tasks()),
                selectors={m: sha256(panel.finite_positions.render(r)).hexdigest() for m, _, _, r in groups()},
                models=MODELS)


def _witness(c, f):
    if (f["site"]["byteOffset"] != dict(start=c["start"], end=c["end"])
            or f["origin"]["byteOffset"] != dict(start=c["originStart"], end=c["originEnd"])
            or f["relation"] != c["relation"] or f["selection"] != c["model"]
            or f.get("argument") != c["options"].get("argument")):
        return False
    pools = f["objects"]
    if len({p["byteOffset"]["start"] for p in pools}) != len(pools):
        return False
    left, right = f["roots"]
    closures = []
    for root in (left, right):
        seen, todo = set(), [root]
        while todo:
            value = todo.pop()
            if value not in seen:
                if type(value) is not int or not 0 <= value < len(pools):
                    return False
                seen.add(value)
                todo += pools[value]["children"]
        closures.append(seen)
    shared = closures[0] & closures[1]
    actual = "same" if left == right else "nested" if shared else "separate"
    return (actual == c["relation"] and f["shared"] == sorted(shared)
            and c["source"].encode()[f["value"]["byteOffset"]["start"]:f["value"]["byteOffset"]["end"]] == b"view")


def score(packet):
    _check(packet.keys() == MODELS.keys(), "different groups")
    results = {}
    for model, rows, files, rules in groups():
        results[model] = panel.score(packet[model], rows, [model], QUEUE, _witness, files, rules)
    return results


def layer(scores):
    return _json([row for m, rows, _, rules in groups()
                  for row in panel.layer(scores[m], rows, {m: MODELS[m]}, rules, m+".yml")])


def capture(folder):
    folder.mkdir(parents=True, exist_ok=False)
    packet, times = {}, {}
    for m, rows, files, rules in groups():
        (folder / (m+".yml")).write_bytes(panel.finite_positions.render(rules))
        packet[m], times[m] = record_panel.collect(rows, files, rules, QUEUE)
    scores = score(packet)
    atlas._save(folder / "checks.json", dict(engine=engine_digest(), registration=register(), timesNs=times,
                raw=branch_probe.save(folder / "replies.json.gz", packet), scores=atlas._hash(scores)))
    (folder / "layer.json").write_bytes(layer(scores))
    for model in MODELS:
        print(model, dict(scores[model][model]["total"]))


def observations(folder=ROOT):
    checks = read(folder / "checks.json")
    _check(register() == checks["registration"], "changed grading inputs")
    for m, _, _, rules in groups():
        _check((folder / (m+".yml")).read_bytes() == panel.finite_positions.render(rules), "changed locator")
    scores = score(branch_probe.load(folder / "replies.json.gz", checks["raw"]))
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
