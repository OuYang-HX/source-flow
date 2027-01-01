"""Hand-labelled handle questions under an explicit marker contract."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

from evaluation.cwe.replay import engine_digest
from . import (atlas, branch_probe, call_observations as call_panel, handle_cases, helper_local_cases,
               measure_study as metric)
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "handle"
MODELS = {"released-use": 910, "lost-reference": 773}


def tasks():
    rows = {}
    for c in handle_cases.cases():
        option = dict(model=c["model"], acquire="issue", use="color", release="retire")
        rows[c["id"]] = dict(c, options=option, fact="handle_state")
    _check(len(rows) == len({c["source"] for c in rows.values()}) == 240, "changed or repeated sources")
    _check(Counter(c["model"] for c in rows.values()) ==
           {"released-use": 120, "lost-reference": 120}, "different denominator")
    return rows


def register():
    paths = [Path(m.__file__) for m in (call_panel, handle_cases, helper_local_cases,
                                        metric, call_panel.finite_positions, call_panel.operands_probe)]
    return dict(scripts={p.name: digest(p) for p in (Path(__file__), *paths)}, cases=atlas._hash(tasks()),
                selector=sha256(call_panel.SELECTOR).hexdigest(), models=MODELS)


def _witness(c, fact):
    # Independently replay the public event stream. Original labels are
    # hand-derived, not manufactured by this consistency check.
    data = c["source"].encode()
    states, slots = [], {}
    events = fact["events"]
    pending = None
    if not events or events[-1]["role"] != "use" or len(events[-1]["sites"]) != 1:
        return False
    for event in events:
        role, idx, sites = event["role"], event["handle"], event["sites"]
        if not sites or type(idx) is not int or idx < 0:
            return False
        for p in sites:
            span = p["byteOffset"]
            begin, end = span["start"], span["end"]
            if not 0 <= begin < end <= len(data) or p["line"] != 1 + data[:begin].count(b"\n"):
                return False
        fragment = data[begin:end]
        if role in ("acquire", "use", "release"):
            marker = c["options"][role].encode()
            if not re.fullmatch(marker + rb"\([a-z0-9]+\)", fragment):
                return False
        if pending is not None and role != "lost":
            return False
        if role == "acquire":
            if idx != len(states):
                return False
            states.append("live")
        elif idx >= len(states) or states[idx] == "lost":
            return False
        elif role == "bind":
            slot = event["slot"]
            old = slots.get(slot)
            slots[slot] = idx
            if old is not None and states[old] == "live" and old not in slots.values():
                pending = old, slot
        elif role == "lost":
            if pending != (idx, event["slot"]):
                return False
            states[idx] = "lost"
            pending = None
        elif role in ("release", "use"):
            if idx not in slots.values():
                return False
            if role == "release":
                states[idx] = "released"
        else:
            return False
    present = states[idx] == "released" if c["model"] == "released-use" else "lost" in states
    return (states == fact["handles"] and idx == fact["selectedHandle"]
            and (begin, end) == (c["start"], c["end"]) and pending is None
            and present == (fact["comparison"] == "present"))


def score(packet):
    rows = tasks()
    scan = call_panel.account(rows, packet)

    def one(k, c):
        reply = packet["answers"].get(k)
        regular = c["group"] == "regular"
        counts = Counter(inputs=1, missing=int(reply is None))
        counts["regular" if regular else "guards"] += 1
        actual, exact = None, False
        if reply is not None:
            reason = reply["reason"]
            _check(reason in ("solved", "unsupported", "exhausted"), "unexpected decision")
            ans = reply["answer"]
            _check(ans["file"] == c["file"] and ans["language"] == c["language"] and
                   ans["byteOffset"] == dict(start=c["start"], end=c["end"]), "changed selection")
            f = ans["facts"][c["fact"]]
            actual = f["comparison"]
            counts[reason] += 1
            if reason == "solved":
                _check(actual in ("present", "absent") and f["complete"] and not f["reasons"]
                       and f["assumptions"] and f["model"] == c["model"], "inconsistent decision")
                exact = actual == c["expected"] and _witness(c, f)
                counts["events"] += len(f["events"])
            else:
                _check(actual == "unknown" and not f["events"] and not f["handles"] and not f["complete"]
                       and f["reasons"], "partial handle trace")
        sent = actual in ("present", "unknown")
        counts["selected"] += int(sent)
        if regular:
            positive = c["expected"] == "present"
            counts[metric._matrix(positive, sent)] += 1
            counts["locate_" + metric._matrix(positive, reply is not None)] += 1
            counts["unknown" if actual in (None, "unknown") else "exact" if exact else "wrong"] += 1
        else:
            counts["guardFailures"] += int(actual != "unknown")
        return counts

    return dict(scan=scan, **{m: metric._summarize({k: v for k, v in rows.items() if v["model"] == m}, one)
                              for m in MODELS})


def layer(scores):
    return _json(list(call_panel.layer(scores, tasks(), MODELS)))


def capture(folder):
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "calls.yml").write_bytes(call_panel.SELECTOR)
    packet, times = call_panel.collect(tasks())
    scores = score(packet)
    atlas._save(folder / "checks.json", dict(engine=engine_digest(), registration=register(), timesNs=times,
                raw=branch_probe.save(folder / "replies.json.gz", packet), scores=atlas._hash(scores)))
    (folder / "layer.json").write_bytes(layer(scores))
    for model in MODELS:
        print(model, dict(scores[model]["total"]))


def observations(folder=ROOT):
    checks = read(folder / "checks.json")
    _check(register() == checks["registration"] and (folder / "calls.yml").read_bytes() == call_panel.SELECTOR,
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
