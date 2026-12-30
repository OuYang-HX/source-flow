"""Recompute complete comparisons for typed batches. No fixture execution."""
from collections import Counter
import json
from statistics import median

from . import batch_metrics as timing, batch_parity as parity, decision_costs as legacy
from .replay import _check
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "packed"
ENGINE = "2993c8b1968f06599fc3342595c22cc168a106533305bcc93ffa5ae6f656f049"
HOSTS = ("linux-a", "linux-b", "windows")
MEASUREMENT = "96113be81397b142f37080f19896d5c69a1cff31fc07255041b95b67f6fd42b6"
COLLECTOR = "7a4785e389fdbd330e0ac2cbcd9e1f657e1bf2715386d2492ec58946694c1aff"


def compare_rows(folder):
    a, b = (folder / name for name in ("prior.json", "current.json"))
    grade = parity.score(a, b)
    _check(grade == read(folder / "grade.json") and grade["equal"], "decision mismatch")
    stimuli = parity.corpus()
    counts = Counter()
    for path in (a, b):
        packet = read(path)
        for key, requests in stimuli["groups"].items():
            for mode in ("single", "batch"):
                rows = packet["groups"][key][mode]
                for token, (file, start, end) in zip(rows, requests, strict=True):
                    reply = packet["values"][token]
                    why, answer = reply["reason"], reply["answer"]
                    if path == a and mode == "batch":
                        counts[why] += 1
                    if answer is None:
                        _check(why != "solved" and reply["diagnostics"], "missing row")
                        continue
                    _check(answer["file"] == file and answer["byteOffset"] == dict(start=start, end=end)
                           and answer["facts"][stimuli["kind"]]["complete"] is (why == "solved"),
                           "inconsistent selection or status")
    return dict(input=grade["input"], positions=sum(counts.values()), reasons=counts,
                differences=len(grade["failures"]))


def _ratio(case):
    result = median(a / b for a, b in zip(case["A"], case["B"], strict=True))
    _check(result == case["median_A_over_B"], "different paired time")
    return result


def paired(result):
    sources, batches = timing.corpus()
    _check(result["inputs_sha256"] == timing.digest([sources, batches]) and
           result["ok"] is True and result["stage"] == "complete"
           and result["A"] == result["B"] and len(bytes.fromhex(result["A"])) == 32
           and result["orders"] == list(timing.ORDERS) and set(result["cases"]) == set(batches)
           and set(result["statuses"]) == set(batches), "incomplete timing packet")
    total = {s: [0] * len(timing.ORDERS) for s in "AB"}
    ratios, counts = {}, Counter()
    for key, rows in batches.items():
        case, statuses = result["cases"][key], result["statuses"][key]
        _check(set(statuses) <= {"solved", "indeterminate"} and
               all(type(n) is int and n > 0 for n in statuses.values()) and
               case["rows"] == len(rows) == sum(statuses.values()), "lost decisions")
        counts.update(statuses)
        for s in total:
            _check(len(case[s]) == len(timing.ORDERS) and
                   all(type(n) is int and n > 0 for n in case[s]), "invalid sample")
            for i, elapsed in enumerate(case[s]):
                total[s][i] += elapsed
        ratios[key] = _ratio(case)
    _check(all(total[s] == result["total_ns"][s] for s in total), "different totals")
    return dict(decisions=result["A"], statuses=counts, medianNs={s: median(ns) for s, ns in total.items()},
                ratio=_ratio(result["total_ns"]), groups=ratios,
                favorable=sum(a > b for a, b in zip(total["A"], total["B"], strict=True)))


def _signatures(folder):
    return [[r["case"], r["order"], r["typed"]["digest"], r["typed"]["reasons"]]
            for r in map(json.loads, (folder / "pairs.jsonl").read_bytes().splitlines())]


def summarize(folder=ROOT):
    _check(digest(HERE / "batch_metrics.py") == MEASUREMENT and
           digest(HERE / "batch_parity.py") == COLLECTOR, "different protocol")
    hosts = {}
    reference = _signatures(HERE / "results" / "decision_costs")
    for name in HOSTS:
        path = folder / name
        comparison = paired(read(path / "paired.json"))
        detail = {side: legacy.summarize(path / side) for side in "AB"}
        _check(all(_signatures(path / side) == reference for side in detail), "different full answers")
        hosts[name] = dict(paired=comparison, legacy=detail)
    _check(len({v["paired"]["decisions"] for v in hosts.values()}) == 1, "host disagreement")
    return dict(engineSha256=ENGINE, parity=compare_rows(folder / "answers"), hosts=hosts)
