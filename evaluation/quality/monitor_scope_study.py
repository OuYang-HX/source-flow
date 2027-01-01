"""Observe monitor coverage at tagged classroom assignments."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from evaluation.cwe.replay import engine_digest
from . import (atlas, branch_probe, monitor_cards, lazy_paints,
               record_panel, site_panel as panel)
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "monitor_scope"
QUEUE = "monitor-scope"
MODELS = dict(shared=567, monitor=574, common=662, singleton=1096, double=609)
RULES = {"write-java": "assignment_expression"}
SELECTOR = panel.finite_positions.render(RULES)


def tasks():
    rows = {}
    for module in (monitor_cards, lazy_paints):
        for c in module.cases():
            rows[c["id"]] = dict(c, fact="monitor_scope", options=dict(model=c["model"]))
    _check(len(rows) == len({c["source"] for c in rows.values()}) == 60, "changed or repeated sources")
    _check(Counter(c["model"] for c in rows.values()) == dict.fromkeys(MODELS, 12), "changed denominator")
    return rows


def register():
    paths = [Path(m.__file__) for m in (monitor_cards, lazy_paints, record_panel, panel,
                                        panel.question_panel, panel.metric, panel.finite_positions)]
    return dict(scripts={p.name: digest(p) for p in (Path(__file__), *paths)}, cases=atlas._hash(tasks()),
                selector=sha256(SELECTOR).hexdigest(), models=MODELS)


def _witness(c, f):
    if (f["model"] != c["model"] or f["site"]["byteOffset"] != dict(start=c["start"], end=c["end"])
            or len(f["locks"]) != c["depth"] or f["volatile"] != c.get("volatile", False)):
        return False
    raw = c["source"].encode()
    for lock in f["locks"]:
        a, b = (lock["site"]["byteOffset"][k] for k in ("start","end"))
        if not (0 <= a < c["start"] < c["end"] < b <= len(raw)) or b"synchronized" not in raw[a:b]:
            return False
    if c["model"] == "common":
        return f["peer"]["site"]["byteOffset"] == dict(start=c["peerStart"], end=c["peerEnd"])
    tests = {"singleton": 1, "double": 2}.get(c["model"], 0)
    return (len(f["checks"]) == tests and all(
        b"null" in raw[t["site"]["byteOffset"]["start"]:t["site"]["byteOffset"]["end"]]
        for t in f["checks"]))


def score(packet):
    rows = tasks()
    return panel.score(packet, rows, MODELS, QUEUE, _witness, panel.population(rows, "write"), RULES)


def layer(scores):
    return _json(list(panel.layer(scores, tasks(), MODELS, RULES, "writes.yml")))


def capture(folder):
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "writes.yml").write_bytes(SELECTOR)
    rows = tasks()
    packet, times = record_panel.collect(rows, panel.population(rows, "write"), RULES, QUEUE)
    scores = score(packet)
    atlas._save(folder / "checks.json", dict(engine=engine_digest(), registration=register(), timesNs=times,
                raw=branch_probe.save(folder / "replies.json.gz", packet), scores=atlas._hash(scores)))
    (folder / "layer.json").write_bytes(layer(scores))
    for model in MODELS:
        print(model, dict(scores[model]["total"]))


def observations(folder=ROOT):
    checks = read(folder / "checks.json")
    _check(register() == checks["registration"] and (folder / "writes.yml").read_bytes() == SELECTOR,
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
