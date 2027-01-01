"""Score whole call sites with the actual review API and its context queue."""
from collections import Counter
import json
from time import perf_counter_ns

from jstring.review import review
from jstring.review_context import context_json
from . import call_observations as calls, finite_positions, measure_study as metric, question_panel
from .replay import _check


def collect(rows, question):
    files = calls.population(rows)
    start = perf_counter_ns()
    hits = finite_positions.collect(files, calls.RULES)
    times = Counter(locate=perf_counter_ns()-start)
    _, reached = finite_positions.account(files, calls.RULES, hits)
    answers = {}
    for key, c in rows.items():
        if key not in reached:
            continue
        a, b, path = c["start"], c["end"], c["file"]
        raw = c["source"].encode()
        record = dict(file=path, ruleId=calls.label(c), text=raw[a:b].decode(),
                      range=dict(byteOffset=dict(start=a, end=b)))
        start = perf_counter_ns()
        report = review(None, {path: raw}, [record], facts=c["fact"], whole_match=True, contract=c["options"])
        first = perf_counter_ns()
        plain = context_json(report)
        second = perf_counter_ns()
        filtered = context_json(report, queue=question)
        last = perf_counter_ns()
        times.update(review=first-start, plain=second-first, queue=last-second)
        answers[key] = dict(report=report, plain=len(plain), size=len(filtered), queue=json.loads(filtered)["queue"])
    return dict(hits=hits, answers=answers), dict(times)


def score(packet, rows, models, question, witness):
    scan, reached = finite_positions.account(calls.population(rows), calls.RULES, packet["hits"])
    _check(packet["answers"].keys() == reached, "missing or extra decisions")

    def one(k, c):
        regular = c["group"] == "regular"
        counts = Counter(inputs=1, missing=int(k not in reached))
        counts["regular" if regular else "guards"] += 1
        actual, sent, exact = None, False, False
        if k in reached:
            # The selected range here is the whole expression. There is no metavariable lookup.
            selected = dict(c, argStart=c["start"], argEnd=c["end"])
            f, sent, size = question_panel.check_page(packet["answers"][k], selected, question)
            counts.update(size)
            actual = f["comparison"]
            status = f["status"]
            _check(status in ("solved", "unsupported", "exhausted"), "unexpected decision")
            counts[status] += 1
            if status == "solved":
                _check(actual in ("present", "absent") and f["complete"] and not f["reasons"]
                       and f["assumptions"], "inconsistent decision")
                exact = actual == c["expected"] and witness(c, f)
            else:
                _check(actual == "unknown" and not f["complete"] and f["reasons"], "partial answer")
        counts["selected"] += int(sent)
        if regular:
            positive = c["expected"] == "present"
            counts[metric._matrix(positive, sent)] += 1
            counts["locate_" + metric._matrix(positive, k in reached)] += 1
            counts["unknown" if actual in (None, "unknown") else "exact" if exact else "wrong"] += 1
        else:
            counts["guardFailures"] += int(actual != "unknown" or not sent)
        return counts

    return dict(scan=scan, **{m: metric._summarize({k: v for k, v in rows.items() if v["model"] == m}, one)
                              for m in models})
