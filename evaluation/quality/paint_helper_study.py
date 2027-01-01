"""Compare two text-helper contracts on one captured set of hand-labelled arguments."""
import argparse
from collections import Counter
import json
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring.review import review
from jstring.review_context import context_json
from . import atlas, branch_probe, measure_study, paint_helper_cases, question_panel as panel
from .replay import _check
from .scaling import HERE, read

ROOT = HERE / "results" / "paint_helper"
QUEUE = "input-influence"
OPTIONS = dict(direct=dict(model="text", mask=1), locals=dict(model="text", mask=1, helpers="locals"))


def tasks():
    rows = {c["id"]: dict(c, fact="input_influence") for c in paint_helper_cases.cases()}
    _check(len(rows) == len({c["source"] for c in rows.values()}) == 112, "changed cases")
    return rows


def register():
    return panel.register(__file__, paint_helper_cases, tasks(), OPTIONS)


def collect(rows):
    start = perf_counter_ns()
    hits = panel.locate(rows)
    times = Counter(locate=perf_counter_ns()-start)
    _, reached = panel.account(rows, hits)
    answers = {mode: {} for mode in OPTIONS}
    for i, (k, c) in enumerate(rows.items()):
        if k not in reached:
            continue
        hit = next(h for h in hits[k] if h == panel.position(c))
        raw = c["source"].encode()
        a, b, lo, hi = hit
        capture = dict(text=raw[lo:hi].decode(), range=dict(byteOffset=dict(start=lo, end=hi)))
        record = dict(file=c["file"], ruleId=panel.calls.label(c), text=raw[a:b].decode(),
                      range=dict(byteOffset=dict(start=a, end=b)), metaVariables=dict(single={"X": capture}))
        for mode in list(OPTIONS)[::1 if i % 2 else -1]:
            start = perf_counter_ns()
            report = review(None, {c["file"]: raw}, [record], captures="X", facts=c["fact"],
                            contract=OPTIONS[mode], include_values=True)
            first = perf_counter_ns()
            plain = context_json(report)
            filtered = context_json(report, queue=QUEUE)
            times.update({mode: first-start, mode+"Pages": perf_counter_ns()-first})
            answers[mode][k] = dict(report=report, plain=len(plain), size=len(filtered),
                                    queue=json.loads(filtered)["queue"])
    return dict(hits=hits, answers=answers), dict(times)


def _witness(c, f):
    table = c["outcomes"]
    live = [i for i, text in enumerate(table) if text is not None]
    if (f["model"] != "text" or f["selected"] != [0] or f["radices"] != [2] or f["rows"] != 2
            or f["reached"] != len(live) or f["point"]["byteOffset"] !=
            dict(start=c["argStart"], end=c["argEnd"])):
        return False
    if len(live) == 1:
        return (f["changesReach"] and f["reachWitness"] == [live[0], 1-live[0]]
                and not f["changesValue"] and f["changeWitness"] is None)
    differs = table[0] != table[1]
    return (not f["changesReach"] and f["reachWitness"] is None and f["changesValue"] == differs
            and f["changeWitness"] == ([0, 1] if differs else None))


def score(packet):
    rows = tasks()
    scan, reached = panel.account(rows, packet["hits"])
    answers = packet["answers"]
    _check(answers.keys() == OPTIONS.keys() and all(a.keys() == reached for a in answers.values()),
           "unaligned modes or files")
    grades = {}

    def one(k, c):
        actual, exact, sent = None, False, False
        counts = Counter(inputs=1, missing=int(k not in reached))
        if k in reached:
            f, sent, size = panel.check_page(answers[mode][k], c, QUEUE)
            counts.update(size)
            actual = f.get("comparison", "unknown")
            if f["complete"]:
                _check(f["status"] == "solved" and f["assumptions"] and not f["reasons"], "invalid conclusion")
                exact = actual == c["expected"] and _witness(c, f)
            else:
                _check(actual == "unknown" and f["reasons"], "partial answer")
        counts["selected"] += int(sent)
        if c["expected"] == "unknown":
            counts.update(guards=1, guardFailures=int(actual != "unknown" or not sent))
        else:
            counts[measure_study._matrix(c["expected"] != "stable", sent)] += 1
            counts["unknown" if actual in (None, "unknown") else "exact" if exact else "wrong"] += 1
            counts["reachOnlySelected"] += int(c["expected"] == "reach-only" and sent)
        grades.setdefault(k, []).append((bool(exact), sent))
        return counts

    result = {"scan": scan}
    for mode in OPTIONS:
        result[mode] = measure_study._summarize(rows, one)
    result["paired"] = Counter(gained=sum(not a[0] and b[0] for a, b in grades.values()),
                               lost=sum(a[0] and not b[0] for a, b in grades.values()),
                               deferred=sum(a[1] and not b[1] for a, b in grades.values()),
                               added=sum(not a[1] and b[1] for a, b in grades.values()))
    return result


def capture(folder):
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "calls.yml").write_bytes(panel.selector(tasks()))
    packet, times = collect(tasks())
    result = score(packet)
    atlas._save(folder / "checks.json", dict(engine=engine_digest(), registration=register(), timesNs=times,
                raw=branch_probe.save(folder / "replies.json.gz", packet), scores=atlas._hash(result)))
    print(result["paired"])


def observations(folder=ROOT):
    checks = read(folder / "checks.json")
    _check(register() == checks["registration"] and (folder / "calls.yml").read_bytes() == panel.selector(tasks()),
           "changed tasks or rules")
    scores = score(branch_probe.load(folder / "replies.json.gz", checks["raw"]))
    _check(atlas._hash(scores) == checks["scores"], "changed grading")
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
