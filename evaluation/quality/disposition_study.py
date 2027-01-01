"""Independent, manually labelled disposition questions at whole calls."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from evaluation.cwe.replay import engine_digest
from . import (atlas, branch_probe, call_observations as calls, disposition_cases, handle_cases,
               helper_local_cases, whole_panel as panel)
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "disposition"
QUEUE = "handle-state"
MODELS = {"outstanding-end": 401, "double-release": 415, "wrong-family": 762,
          "uncleared-release": 226, "peak-cost": 1325}
# Native storage analogies are deliberately limited. All ten grammars are still evaluated.
LIMITED = {401, 415, 762}


def tasks():
    rows = {c["id"]: dict(c, fact="handle_state") for c in disposition_cases.cases()}
    _check(len(rows) == len({c["source"] for c in rows.values()}) == 600, "changed or repeated sources")
    _check(Counter(c["model"] for c in rows.values()) == dict.fromkeys(MODELS, 120), "different denominator")
    return rows


def register():
    paths = [Path(m.__file__) for m in (disposition_cases, handle_cases, helper_local_cases, panel,
                                        panel.question_panel, panel.metric, calls, calls.finite_positions,
                                        calls.operands_probe)]
    return dict(scripts={p.name: digest(p) for p in (Path(__file__), *paths)}, cases=atlas._hash(tasks()),
                selector=sha256(calls.SELECTOR).hexdigest(), models=MODELS, limited=sorted(LIMITED))


def _witness(c, f):
    data = c["source"].encode()
    events, selected = f["events"], f["selectedHandle"]
    if (not events or f["model"] != c["model"] or selected != events[-1]["handle"]
            or len(events[-1]["sites"]) != 1
            or events[-1]["sites"][0]["byteOffset"] != dict(start=c["start"], end=c["end"])):
        return False
    # Recount obligations, writes and charges independently from the text at the reported locations.
    family, released, written, due = {}, set(), set(), {}
    peak = 0
    for index, event in enumerate(events):
        idx, role = event["handle"], event["role"]
        for p in event["sites"]:
            start, end = (p["byteOffset"][k] for k in ("start", "end"))
            if not 0 <= start < end <= len(data) or p["line"] != data[:start].count(b"\n") + 1:
                return False
        if role in ("bind", "lost"):
            continue
        name, _, arg = data[start:end-1].decode().partition("(")
        if name != c["options"][role]:
            return False
        if name in ("issue", "mix"):
            if idx in family:
                return False
            family[idx] = name
            due[idx] = int(arg)
            peak = max(peak, sum(due.values()))
        elif idx not in family:
            return False
        elif name == "color":
            written.add(idx)
        elif name == "wipe":
            written.discard(idx)
        elif index < len(events) - 1:
            released.add(idx)
            due.pop(idx, None)
    model = c["model"]
    if model == "peak-cost":
        return (f["current"], f["peak"], f["maximum"]) == (sum(due.values()), peak, 10)
    if model == "outstanding-end":
        return f["atEnd"] and f["outstanding"] == sorted(family.keys() - released)
    if model == "wrong-family":
        condition = (family[selected], name) in {("issue", "drain"), ("mix", "retire")}
    elif model == "uncleared-release":
        condition = selected in written
    else:
        condition = selected in released
    return condition == (f["comparison"] == "present")


def score(packet):
    return panel.score(packet, tasks(), MODELS, QUEUE, _witness)


def layer(scores):
    return _json([r for r in calls.layer(scores, tasks(), MODELS)
                  if r["cwe"] not in LIMITED or r["language"] in ("c", "cpp")])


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
