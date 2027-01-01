"""One selection pass for conditional identities, with the previous mode as a control."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring.review import review
from jstring.review_context import context_json
from . import (atlas, branch_probe, call_observations as calls, finite_positions, handle_cases,
               helper_local_cases, split_handle_cases, studio_resource_cases, typestate_study as straight,
               whole_panel as panel)
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "split_handles"
MODELS = dict(unpack=174, leave=1465, pool=1072, deadline=1088)
QUEUE = "handle-state"


def tasks():
    cards = split_handle_cases.cases() + studio_resource_cases.cases()
    rows = {c["id"]: dict(c, fact="handle_state") for c in cards}
    _check(len(cards)==len(rows)==len({c["source"] for c in cards}), "repeated identity or source")
    groups = {}
    for c in cards:
        key = c["language"], c["model"], c["split"]
        groups.setdefault(key, Counter())[c["expected"]] += 1
        states = c["states"]
        if c["expected"] == "unknown":
            _check(not states and c["group"] == "protection", "invalid guard")
        else:
            flags = c["options"]["allowed"]
            _check(c["group"] == "regular" and len(states) == 4 and
                   all(type(s) is int and s >= 0 for s in states) and
                   (c["expected"] == "present") == any(not flags & (1 << s) for s in states),
                   "invalid manual state labels")
    for lang in helper_local_cases._EXTENSIONS:
        for model in MODELS:
            for split in ("calibration", "heldout"):
                n = groups.pop((lang, model, split))
                _check(n["present"] == n["absent"] == 2 and 1 <= n["unknown"] <= 2, "different inventory")
    _check(not groups, "unexpected group")
    return rows


def register():
    modules = (split_handle_cases, studio_resource_cases, handle_cases, helper_local_cases, panel,
               panel.question_panel, panel.metric, calls, finite_positions, calls.operands_probe, straight)
    paths = [Path(__file__), *(Path(m.__file__) for m in modules)]
    return dict(scripts={p.name:digest(p) for p in paths}, cases=atlas._hash(tasks()),
                selector=sha256(calls.SELECTOR).hexdigest(), models=MODELS)


def _witness(c, f):
    seen = {}
    if f["branches"] != "zero-tests" or f["inputs"] != 4 or len(f["parameters"]) != 2:
        return False
    for part in f["paths"]:
        state = part["selectedState"]
        if not straight._witness(dict(c, state=state), part):
            return False
        rows = list(range(4))
        for test in part["tests"]:
            p = test["parameter"]
            span = test["site"]["byteOffset"]
            if p not in (0, 1) or not 0 <= span["start"] < span["end"] <= c["start"]:
                return False
            rows = [i for i in rows if (((i >> (1-p)) & 1 == 0) == test["equal"]) == test["taken"]]
        if not rows or rows != part["rows"] or set(rows).intersection(seen):
            return False
        seen.update(dict.fromkeys(rows, state))
    return (seen == dict(enumerate(c["states"])) and
            f["disallowed"] == [i for i,s in enumerate(c["states"]) if not c["options"]["allowed"] & 1 << s])


def score(packet):
    result = panel.score(packet, tasks(), MODELS, QUEUE, _witness)
    def baseline(c, f):
        states = set(c["states"])
        return len(states) == 1 and straight._witness(dict(c, state=next(iter(states))), f)
    old = panel.score(dict(hits=packet["hits"], answers=packet["previous"]), tasks(), MODELS, QUEUE, baseline)
    for name in MODELS:
        result[name]["previous"] = old[name]["total"]
    return result


def _one(c, new, times):
    a, b, path = c["start"], c["end"], c["file"]
    raw = c["source"].encode()
    record = dict(file=path,ruleId=calls.label(c),text=raw[a:b].decode(),
                  range=dict(byteOffset=dict(start=a, end=b)))
    options = dict(c["options"])
    if not new:
        del options["branches"]
    label = "split" if new else "previous"
    start = perf_counter_ns()
    report = review(None, {path:raw}, [record], facts=c["fact"], whole_match=True, contract=options)
    mid = perf_counter_ns()
    page = context_json(report, queue=QUEUE)
    times[label+"Page"] += perf_counter_ns()-mid
    times[label] += mid-start
    return dict(report=report, plain=len(context_json(report)), size=len(page), queue=json.loads(page)["queue"])


def capture(folder):
    rows, times = tasks(), Counter()
    files = calls.population(rows)
    start = perf_counter_ns()
    hits = finite_positions.collect(files, calls.RULES)
    times["locate"] = perf_counter_ns()-start
    _, reached = finite_positions.account(files, calls.RULES, hits)
    packet = dict(hits=hits, previous={}, answers={})
    for i,(key, c) in enumerate(rows.items()):
        if key in reached:
            for new in ((True, False) if i%2 else (False, True)):
                packet["answers" if new else "previous"][key] = _one(c, new, times)
    scores = score(packet)
    folder.mkdir(parents=True, exist_ok=False)
    (folder/"calls.yml").write_bytes(calls.SELECTOR)
    atlas._save(folder/"checks.json", dict(engine=engine_digest(), registration=register(), timesNs=times,
                raw=branch_probe.save(folder/"replies.json.gz", packet), scores=atlas._hash(scores)))
    (folder/"layer.json").write_bytes(_json(list(calls.layer(scores, rows, MODELS))))


def observations(folder=ROOT):
    checks = read(folder/"checks.json")
    _check(register()==checks["registration"] and (folder/"calls.yml").read_bytes()==calls.SELECTOR,
           "different contracts or rules")
    scores = score(branch_probe.load(folder/"replies.json.gz", checks["raw"]))
    _check(checks["scores"] == atlas._hash(scores) and
           (folder/"layer.json").read_bytes() == _json(list(calls.layer(scores, tasks(), MODELS))),
           "different scores or evidence")
    return scores


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path)
    args = parser.parse_args()
    if args.capture:
        capture(args.capture)
    result = observations(args.capture or ROOT)
    for name in MODELS:
        print(name, dict(result[name]["total"]))
