"""Compare ticket histograms and independently score review queues."""
from collections import Counter

ARMS = ("before", "after")
LABELS = ("all", "mixed", "none")


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _pairs(rows):
    _require(type(rows) is list and all(
        type(r) is list and len(r) == 2 and
        all(type(x) is int and 0 <= x <= 2 for x in r) for r in rows),
        "expected pairs of integer states")
    return list(map(tuple, rows))


def _truth(case):
    rows = case["rows"]
    if case["group"] == "protection":
        _require(rows is None, "unexpected protection rows")
        return None
    pairs = _pairs(rows)
    _require(case["group"] == "regular" and len(pairs) == 4, "expected four regular rows")
    bad = sum(2 in pair for pair in pairs)
    label = "none" if bad == 4 else "mixed" if bad else "all"
    counts = Counter(pairs)
    return dict(status=label, states=list(map(list, sorted(counts))),
                counts=[counts[p] for p in sorted(counts)])


def _validate(answer):
    if answer is None:
        return
    _require(type(answer) is dict and set(answer) == {"status", "states", "counts"}
             and answer["status"] in LABELS, "invalid response")
    pairs, counts = _pairs(answer["states"]), answer["counts"]
    _require(pairs == sorted(set(pairs)) and type(counts) is list
             and len(pairs) == len(counts) > 0
             and all(type(n) is int and n > 0 for n in counts), "invalid histogram")


def _span(pair):
    _require(type(pair) is list and len(pair) == 2 and all(type(x) is int for x in pair)
             and 0 <= pair[0] < pair[1], "invalid byte span")
    return tuple(pair)


def _located(cases, points, results):
    ids = set()
    located = set()
    _require(type(points) is dict and type(results) is dict and set(results) == set(ARMS),
             "invalid points or arms")
    for case in cases:
        key = case["id"]
        _require(type(key) is str and key not in ids and type(points.get(key)) is list,
                 "invalid ID or points")
        ids.add(key)
        spans = set(map(_span, points[key]))
        _require(len(spans) == len(points[key]), "duplicate point")
        if _span([case["start"], case["end"]]) in spans:
            located.add(key)
    _require(set(points) == ids, "unexpected points")
    for arm in ARMS:
        _require(type(results[arm]) is dict and set(results[arm]) == located,
                 "answers must match located targets")
    return located


def _summary():
    regular = {}
    for arm in ARMS:
        regular[arm] = dict(
            total=0, exact=0, wrong=0, unresolved=0, missed=0, regressions=0,
            sent=0, TP=0, FP=0, TN=0, FN=0,
            confusion={s: dict.fromkeys((*LABELS, "unresolved", "missed"), 0)
                       for s in LABELS})
    return dict(regular=regular, protection={
        arm: dict(total=0, refused=0, wrong=0, missed=0, regressions=0)
        for arm in ARMS})


def _decision(truth, located, answer):
    _validate(answer)
    if truth is None:
        outcome = "missed" if not located else "refused" if answer is None else "wrong"
        return dict(outcome=outcome)
    if answer is None:
        outcome = prediction = "unresolved" if located else "missed"
    else:
        prediction = answer["status"]
        outcome = "exact" if answer == truth else "wrong"
    sent = located and prediction != "all"
    positive = truth["status"] != "all"
    queue = ("T" if sent == positive else "F") + ("P" if sent else "N")
    return dict(outcome=outcome, prediction=prediction, sent=sent, queue=queue)


def grade(cases, points, results):
    """Confusion rows are true labels. Only a located all response suppresses review among hits."""
    located = _located(cases, points, results)
    total, languages, records = _summary(), {}, []
    for case in cases:
        key, language, group = case["id"], case["language"], case["group"]
        if language not in languages:
            languages[language] = _summary()
        truth = _truth(case)
        record = {k: case[k] for k in ("id", "language", "file", "start", "end", "group")}
        record.update(expected=truth, located=key in located, points=points[key])
        for arm in ARMS:
            answer = results[arm].get(key)
            decision = _decision(truth, key in located, answer)
            outcome = decision["outcome"]
            success = "refused" if truth is None else "exact"
            regression = (arm == "after" and record["before"]["outcome"] == success
                          and outcome != success)
            record[arm] = dict(decision, answer=answer, regression=regression)
            for summary in (total, languages[language]):
                stats = summary[group][arm]
                stats["total"] += 1
                stats[outcome] += 1
                stats["regressions"] += int(regression)
                if truth is not None:
                    stats["confusion"][truth["status"]][decision["prediction"]] += 1
                    stats[decision["queue"]] += 1
                    stats["sent"] += int(decision["sent"])
        records.append(record)
    return dict(total=total, languages=languages, records=records)
