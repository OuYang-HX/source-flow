"""Single Java field declarations under explicitly chosen classroom policies."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from evaluation.cwe.replay import engine_digest
from . import (atlas, branch_probe, member_cards, member_routes_cases,
               record_panel, site_panel as panel)
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "member_policy"
QUEUE = "member-policy"
MODELS = dict(package=487, open=766, variable=493, inner=492, copy=498, persist=499, publicUse=767)
RULES = {"member-java": "field_declaration"}
SELECTOR = panel.finite_positions.render(RULES)


def tasks():
    rows = {}
    for module in (member_cards, member_routes_cases):
        for c in module.cases():
            rows[c["id"]] = dict(c, fact="member_policy", options=dict(model=c["model"]))
    _check(len(rows) == len({c["source"] for c in rows.values()}) == 84, "changed or repeated sources")
    _check(Counter(c["model"] for c in rows.values()) == dict.fromkeys(MODELS, 12), "changed denominator")
    return rows


def register():
    paths = [Path(m.__file__) for m in (member_cards, member_routes_cases, record_panel, panel,
                                        panel.question_panel, panel.metric, panel.finite_positions)]
    return dict(scripts={p.name: digest(p) for p in (Path(__file__), *paths)}, cases=atlas._hash(tasks()),
                selector=sha256(SELECTOR).hexdigest(), models=MODELS)


def _witness(c, fact):
    if (fact["site"]["byteOffset"] != dict(start=c["start"], end=c["end"])
            or any(fact[k] != c[k] for k in ("model", "access", "final", "nested"))):
        return False
    if c["model"] in ("copy", "persist"):
        text = c["source"]
        return (fact["static"] == ("static " in text) and fact["transient"] == ("transient " in text)
                and fact["markers"] == [s for s in ("java.lang.Cloneable", "java.io.Serializable") if s in text])
    if c["model"] != "publicUse":
        return True
    if fact["hops"] != c["hops"] or len(fact["route"]) != c["hops"]:
        return False
    raw = c["source"].encode()
    for i, pair in enumerate(fact["route"]):
        a, b = (pair["method"]["byteOffset"][k] for k in ("start", "end"))
        x, y = (pair["use"]["byteOffset"][k] for k in ("start", "end"))
        if not (0 <= a < x < y < b <= len(raw) and raw[a:b].startswith(b"private" if i else b"public")):
            return False
        if i + 1 < c["hops"]:
            n = fact["route"][i + 1]["method"]["byteOffset"]
            if raw[x:y].split(b"(")[0] != raw[n["start"]:n["end"]].split(b"(")[0].split()[-1]:
                return False
        elif raw[x:y] not in (b"shade", b"this.shade"):
            return False
    return True


def score(packet):
    rows = tasks()
    return panel.score(packet, rows, MODELS, QUEUE, _witness, panel.population(rows, "member"), RULES)


def layer(scores):
    return _json(list(panel.layer(scores, tasks(), MODELS, RULES, "members.yml")))


def capture(folder):
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "members.yml").write_bytes(SELECTOR)
    rows = tasks()
    packet, times = record_panel.collect(rows, panel.population(rows, "member"), RULES, QUEUE)
    scores = score(packet)
    atlas._save(folder / "checks.json", dict(engine=engine_digest(), registration=register(), timesNs=times,
                raw=branch_probe.save(folder / "replies.json.gz", packet), scores=atlas._hash(scores)))
    (folder / "layer.json").write_bytes(layer(scores))
    for model in MODELS:
        print(model, dict(scores[model]["total"]))


def observations(folder=ROOT):
    checks = read(folder / "checks.json")
    _check(register() == checks["registration"] and (folder / "members.yml").read_bytes() == SELECTOR,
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
