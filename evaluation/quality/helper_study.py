"""Fixed, paired drawing inputs and one archived decision queue."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring import Inspector, Request
from jstring.review_context import context_json
from . import (argument_page_cost, atlas, branch_probe, helper_local_cases as tasks,
               input_queue_study as previous, measure_study as metric, passage_study, trellis_probe)
from .replay import _check
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "helper"
REFERENCE = "18d1e7ef0819ff69f5da5b61f684061fd1b447420935afe8a6676df4c78ee51f"
BEFORE = previous.MODES["arithmetic"]
OPTIONS = {"before": BEFORE, "after": dict(BEFORE, returns="locals")}
PROBE = previous.PROBE


def cases():
    rows = {c["id"]: c for c in tasks.cases()}
    _check(len(rows) == 160, "changed denominator")
    return rows


def register():
    scripts = [Path(mod.__file__) for mod in (tasks, previous, PROBE, passage_study,
                                             trellis_probe, metric, argument_page_cost)]
    return dict(cases=atlas._hash(cases()), reference=REFERENCE, options=OPTIONS,
                scripts={p.name: digest(p) for p in (Path(__file__), *scripts)})


def older():
    return branch_probe.load(previous.ROOT / "choices.json.gz", REFERENCE)


def restore():
    prior = older()
    answers = {}
    for key, c in previous.cases("choices").items():
        if key not in prior["answers"]:
            continue
        report = previous._review(c, OPTIONS["after"])
        plain = context_json(report)
        page = context_json(report, queue=previous.NAME)
        answers[key] = dict(report=report, plain=len(plain), filtered=len(page),
                            queue=json.loads(page)["queue"])
    return dict(anchors=prior["anchors"], answers=answers)


def score_history(packet):
    prior = older()
    _check(prior["anchors"] == packet["anchors"] and packet["answers"].keys() == prior["answers"].keys(),
           "changed prior positions")
    result = {k: previous.score("choices", p) for k, p in (("before", prior), ("after", packet))}
    changes = Counter()
    for key, c in previous.cases("choices").items():
        if key in packet["answers"]:
            a, b = (bool(s["answers"][key]["queue"]["selected"]) for s in (prior, packet))
            changes["added"] += int(not a and b)
            changes["removed"] += int(a and not b)
            changes["regressed"] += int(a != b and b == (c["expected"] == "defer"))
    return dict(**result, changes=changes)


def collect():
    rows = cases()
    anchors = PROBE.points("motif", list(rows.values()), os.environ.get("AST_GREP", "ast-grep"))
    times, answers = {arm: [] for arm in OPTIONS}, {}
    for i in range(3):
        for arm in (reversed(OPTIONS) if i % 2 else OPTIONS):
            total = 0
            for key, c in rows.items():
                if not PROBE.located("motif", c, anchors):
                    continue
                start = perf_counter_ns()
                query = Request(c["file"], c["start"], c["end"], "argument_sources", OPTIONS[arm])
                result = Inspector({c["file"]: c["source"]}).decide(query).to_dict()
                total += perf_counter_ns() - start
                _check(answers.setdefault(key, {}).setdefault(arm, result) == result, "different structural answer")
            times[arm].append(total)
    return dict(anchors=anchors, answers=answers), times


def score(packet):
    rows = cases()
    hits, replies = packet["anchors"], packet["answers"]
    _check(hits.keys() == rows.keys() and replies.keys() ==
           {k for k, c in rows.items() if PROBE.located("motif", c, hits)}, "changed selections")

    def evaluate(key, c):
        regular = c["group"] == "regular"
        result = Counter(inputs=1, positions=len(hits[key]), missing=int(key not in replies))
        result["regular" if regular else "guards"] += 1
        correct = {}
        for arm in OPTIONS:
            reply = replies[key][arm] if key in replies else None
            record = passage_study._score(c, reply)
            actual = record["outcome"]
            result[arm + "_" + actual] += 1
            result[arm + "_selected"] += int(record["sent"])
            correct[arm] = actual == ("exact" if regular else "refused")
            if regular:
                result[arm + "_" + metric._matrix(c["expected"] != "literal-only", record["sent"])] += 1
        result["regressed"] += int(correct["before"] and not correct["after"])
        return result
    return metric._summarize(rows, evaluate)


def capture(folder):
    folder.mkdir(parents=True, exist_ok=False)
    checks = dict(engine=engine_digest(), registration=register())
    (folder / "arguments.yml").write_bytes(previous.RULE)
    replies, times = collect()
    for name, packet, grade in (("returns", replies, score), ("history", restore(), score_history)):
        scores = grade(packet)
        checks[name] = dict(raw=branch_probe.save(folder / (name + ".json.gz"), packet),
                            scores=atlas._hash(scores))
        print(name, dict(scores.get("total", scores.get("changes", {}))))
    checks["timesNs"] = times
    atlas._save(folder / "checks.json", checks)


def observations(folder=ROOT):
    checks = read(folder / "checks.json")
    _check(checks["registration"] == register() and (folder / "arguments.yml").read_bytes() == previous.RULE,
           "changed inputs or selector")
    results = {}
    for name, grade in (("returns", score), ("history", score_history)):
        info = checks[name]
        packet = branch_probe.load(folder / (name + ".json.gz"), info["raw"])
        results[name] = grade(packet)
        _check(atlas._hash(results[name]) == info["scores"], "changed scoring")
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path)
    parser.add_argument("--verify", type=Path, default=ROOT)
    args = parser.parse_args()
    if args.capture:
        capture(args.capture)
    else:
        print(json.dumps(observations(args.verify), sort_keys=True))
