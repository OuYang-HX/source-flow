"""Declaration-graph properties, never scheduler or runtime behavior."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

from evaluation.cwe.replay import engine_digest
from . import (atlas, branch_probe, call_observations as call_panel, context_cases, helper_local_cases,
               measure_study as metric, reentry_cases)
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "context"
MODELS = {"entry": 1322, "shared-target": 663, "reentry": 1265}
_HEADER = re.compile(rb"\s*(?:static void|void|func|fn|function|def) (\w+)\(")
_CALL = re.compile(rb"\s+((\w+)\(v(?: - 1)?\));?\s*$")


def tasks():
    rows = {}
    for c in context_cases.cases() + reentry_cases.cases():
        option = dict(model=c["model"], entry="tick")
        if option["model"] == "shared-target":
            option["other"] = "peer"
        rows[c["id"]] = dict(c, options=option, fact="call_contexts")
    _check(len(rows) == len({c["source"] for c in rows.values()}) == 336, "changed or repeated sources")
    _check(Counter(c["model"] for c in rows.values()) ==
           {"entry": 120, "shared-target": 120, "reentry": 96}, "different denominator")
    return rows


def register():
    paths = [Path(m.__file__) for m in (call_panel, context_cases, reentry_cases, helper_local_cases,
                                        metric, call_panel.finite_positions, call_panel.operands_probe)]
    return dict(scripts={p.name: digest(p) for p in (Path(__file__), *paths)}, cases=atlas._hash(tasks()),
                selector=sha256(call_panel.SELECTOR).hexdigest(), models=MODELS)


def _graph(c):
    # The authored mini-language has one header or one unqualified call
    # per line. Check the witness without using any analyzer internals.
    declarations, edges = {}, {}
    offset = 0
    owner = None
    for number, line in enumerate(c["source"].encode().splitlines(keepends=True), 1):
        if match := _HEADER.match(line):
            owner = match[1].decode()
            declarations[number] = owner
        elif match := _CALL.fullmatch(line):
            key = offset + match.start(1), offset + match.end(1)
            edges[key] = owner, match[2].decode()
        offset += len(line)
    return declarations, edges


def _witness(c, fact):
    decls, calls = _graph(c)
    selected = c["start"], c["end"]
    target = calls[selected][1]
    if not (fact["target"]["file"] == c["file"] and decls.get(fact["target"]["line"]) == target):
        return False
    roles = ["entry", "other"] if c["model"] == "shared-target" else ["entry"]
    if [e["role"] for e in fact["evidence"]] != roles:
        return False
    for e in fact["evidence"]:
        role, path = e["role"], e["calls"]
        start = c["options"][role]
        if (decls.get(e["declaration"]["line"]) != start or e["declaration"]["file"] != c["file"]
                or e["found"] != bool(path) or len(path) > 8):
            return False
        if not path:
            continue
        active = []
        for point in path:
            span = point["byteOffset"]
            key = span["start"], span["end"]
            if point["file"] != c["file"] or key not in calls or calls[key][0] != start:
                return False
            active.append(start)
            start = calls[key][1]
        if start != target or role == "entry" and key != selected:
            return False
        if c["model"] == "reentry" and target not in active:
            return False
    return (fact["comparison"] == "present") == all(e["found"] for e in fact["evidence"])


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
                counts["witnessCalls"] += sum(len(e["calls"]) for e in f["evidence"])
            else:
                _check(actual == "unknown" and not f["evidence"] and not f["complete"]
                       and f["reasons"], "partial route")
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
