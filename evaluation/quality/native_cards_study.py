"""Compare plain native field copies and by-value passes to annotated input positions."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from evaluation.cwe.replay import engine_digest
from . import (atlas, branch_probe, call_observations as calls, helper_local_cases, native_cards_cases,
               record_panel, whole_panel as panel)
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "native_cards"
QUEUE = "argument-dependency"
RULES = {k: v for k, v in calls.RULES.items() if k in {"call-c", "call-cpp", "call-rs"}}
SELECTOR = calls.finite_positions.render(RULES)
MODELS = dict(notice=210, debug=215, error=209, card=359)


def tasks():
    rows = {}
    for c in native_cards_cases.cases():
        opt = {k: c[k] for k in ("entry", "inputMask", "outputMask")}
        opt["storage"] = c["storage"]
        rows[c["id"]] = dict(c, options=opt, fact="argument_dependency")
    _check(len(rows) == len({c["source"] for c in rows.values()}) == 144, "changed or repeated sources")
    _check(Counter(c["model"] for c in rows.values()) == dict.fromkeys(MODELS, 36), "changed denominator")
    return rows


def register():
    paths = [Path(m.__file__) for m in (native_cards_cases, helper_local_cases, record_panel, panel, panel.question_panel,
                                        panel.metric, calls, calls.finite_positions, calls.operands_probe)]
    return dict(scripts={p.name: digest(p) for p in (Path(__file__), *paths)}, cases=atlas._hash(tasks()),
                selector=sha256(SELECTOR).hexdigest(), models=MODELS)


def _witness(c, fact):
    output = [j for j in range(1) if (1 << j) & c["outputMask"]]
    return (fact["inputMask"] == c["inputMask"] and fact["outputMask"] == c["outputMask"]
            and fact["storage"] == c["storage"] and len(fact["parameters"]) == 3 and len(fact["arguments"]) == 1
            and (c["model"] not in ("error", "card") or
                 fact["invocations"] > 0 and any("component" in row for row in fact["nodes"]))
            and any(r["kind"] == "field" and "allocation" in r and "receiver" in r for r in fact["nodes"])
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
    (folder / "calls.yml").write_bytes(SELECTOR)
    rows = tasks()
    packet, times = record_panel.collect(rows, calls.population(rows), RULES, QUEUE)
    scores = score(packet)
    atlas._save(folder / "checks.json", dict(engine=engine_digest(), registration=register(), timesNs=times,
                raw=branch_probe.save(folder / "replies.json.gz", packet), scores=atlas._hash(scores)))
    (folder / "layer.json").write_bytes(layer(scores))
    for model in MODELS:
        print(model, dict(scores[model]["total"]))


def observations(folder=ROOT):
    checks = read(folder / "checks.json")
    _check(register() == checks["registration"] and (folder / "calls.yml").read_bytes() == SELECTOR,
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
