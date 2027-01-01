"""Visible separators and literal framing in small inert drawing expressions."""
import argparse
from collections import Counter
import json
from pathlib import Path

from evaluation.cwe.replay import engine_digest
from . import atlas, branch_probe, question_panel as panel, separator_cases, framing_cases
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "structure"
QUEUE = "text-structure"
MODELS = dict(argument=141, value=142, record=143, line=144, section=145, expression=146,
              leader=148, quote=149, escape=150, balance=157)
FRAMES = dict(leader=dict(model="leader", token="@"),
              quote=dict(model="quote", quote="'", escape="^"),
              escape=dict(model="escape", escape="^"),
              balance=dict(model="balance", open="[", close="]", quote="'", escape="^"))


def tasks():
    rows = {}
    for c in separator_cases.cases() + framing_cases.cases():
        if "token" in c:
            options = dict(model="separator", token=c["token"], quote="'", escape="^")
        else:
            options = FRAMES[c["model"]]
        rows[c["id"]] = dict(c, options=options, fact="text_structure")
    _check(len(rows) == len({c["source"] for c in rows.values()}) == 840, "changed or repeated sources")
    _check(Counter(c["model"] for c in rows.values()) == dict.fromkeys(MODELS, 84), "different denominator")
    return rows


def register():
    result = panel.register(__file__, separator_cases, tasks(), MODELS)
    result["scripts"]["framing_cases.py"] = digest(Path(framing_cases.__file__))
    return result


def _witness(c, f):
    active = c["matching"]
    return (f["inputs"] == 2 and f["matching"] == active and not f["excluded"]
            and f["other"] == sorted({0, 1}.difference(active))
            and len(f["parameters"]) == 1 and f["parameters"][0]["changesMatch"] == (len(active) == 1)
            and not f["parameters"][0]["changesReach"]
            and f["syntax"] == c["options"]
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
