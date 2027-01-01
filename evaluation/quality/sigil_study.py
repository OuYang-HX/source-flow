"""One positional symbol at a time, assessed over both Boolean inputs."""
import argparse
from collections import Counter
import json
from pathlib import Path

from evaluation.cwe.replay import engine_digest
from . import atlas, branch_probe, question_panel as panel, sigil_cases
from .replay import _check, _json
from .scaling import HERE, read

ROOT = HERE / "results" / "sigil"
QUEUE = "text-shape"
MODELS = {"leading-1": 160, "leading-2": 161, "trailing-1": 162, "trailing-2": 163,
          "interior-1": 164, "interior-2": 165}


def tasks():
    rows = {}
    for c in sigil_cases.cases():
        region, minimum = c["model"].split("-")
        options = dict(region=region, minimum=int(minimum), symbol="~")
        rows[c["id"]] = dict(c, options=options, fact="text_shape")
    _check(len(rows) == len({c["source"] for c in rows.values()}) == 504, "changed or repeated sources")
    _check(Counter(c["model"] for c in rows.values()) == dict.fromkeys(MODELS, 84), "different denominator")
    return rows


def register():
    return panel.register(__file__, sigil_cases, tasks(), MODELS)


def _witness(c, f):
    active = c["matching"]
    return (f["inputs"] == 2 and f["matching"] == active and not f["excluded"]
            and f["other"] == sorted({0, 1}.difference(active))
            and len(f["parameters"]) == 1 and f["parameters"][0]["changesMatch"] == (len(active) == 1)
            and not f["parameters"][0]["changesReach"]
            and all(f[k] == v for k, v in c["options"].items())
            and [p["byteOffset"] for p in f["evidence"] if p["role"] == "selected read"] == [
                dict(start=c["argStart"], end=c["argEnd"])])


def score(packet):
    return panel.score(packet, tasks(), MODELS, QUEUE, _witness)


def layer(scores):
    return _json(list(panel.calls.layer(scores, tasks(), MODELS)))


def capture(folder):
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "calls.yml").write_bytes(panel.selector(tasks()))
    packet, times = panel.collect(tasks(), QUEUE)
    scores = score(packet)
    atlas._save(folder / "checks.json", dict(engine=engine_digest(), registration=register(), timesNs=times,
                raw=branch_probe.save(folder / "replies.json.gz", packet), scores=atlas._hash(scores)))
    (folder / "layer.json").write_bytes(layer(scores))
    for model in MODELS:
        print(model, dict(scores[model]["total"]))


def observations(folder=ROOT):
    checks = read(folder / "checks.json")
    _check(register() == checks["registration"] and (folder / "calls.yml").read_bytes() == panel.selector(tasks()),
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
