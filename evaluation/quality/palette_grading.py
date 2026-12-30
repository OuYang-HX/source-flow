"""Grade plain palette data. Source text is opaque and never evaluated."""

_STATE = {"initial", "final", "value", "index", "aliases"}
_PREFIX = "length-prefix"


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _name(item):
    return type(item) is str and bool(item.strip())


def _mapping(item, keys=None):
    _require(type(item) is dict and all(map(_name, item)), "expected string-keyed dict")
    if keys is not None:
        _require(item.keys() == keys, f"expected keys {sorted(keys)}")


def _row(items):
    _require(type(items) is list and items and all(type(x) is int for x in items),
             "expected nonempty integer list")


def _checks(state, case, sql):
    if sql:
        _row(state)
        return {_PREFIX: state[0] == len(state) - 1}
    _mapping(state, _STATE)
    before, after = state["initial"], state["final"]
    _row(before)
    _row(after)
    _require(len(before) == len(after), "length changed")
    i = state["index"]
    _require(type(i) is int and 0 <= i < len(after), "invalid read index")
    _require(type(state["value"]) is int and state["value"] == after[i],
             "inconsistent read value")
    names = state["aliases"]
    _require(type(names) is list and names and all(map(_name, names))
             and len(set(names)) == len(names), "invalid aliases")
    delta = after.count(case["marker"]) - before.count(case["marker"])
    return {_PREFIX: after[0] == len(after) - 1,
            "no-loss": delta >= 0, "no-gain": delta <= 0}


def _prediction(result, case, sql):
    _mapping(result)
    reason = result.get("reason")
    if reason != "solved":
        _mapping(result, {"reason"})
        _require(reason in ("unsupported", "indeterminate", "exhausted"), "bad reason")
        return None
    _mapping(result, {"reason", "observed", "comparisons"})
    checks = _checks(result["observed"], case, sql)
    flags = result["comparisons"]
    _mapping(flags, checks.keys())
    _require(all(flags[k] is v for k, v in checks.items()), "inconsistent comparisons")
    return checks


def _summary():
    return dict(cases=0, exact=0, wrong=0, unknown=0, misses=0,
                guards=0, passed=0, metrics={})


def _metric():
    def queue():
        return dict(TP=0, FP=0, TN=0, FN=0, queued=0)
    return dict(positives=0, negatives=0, wrong=0, unknown=0, misses=0,
                baseline=queue(), refined=queue())


def _record(summary, status, expected, predicted):
    if expected is None:
        summary["guards"] += 1
        summary["passed"] += status == "passed"
        return
    summary["cases"] += 1
    summary[status] += 1
    hit = status != "misses"
    for key, satisfied in expected.items():
        metric = summary["metrics"].setdefault(key, _metric())
        metric["negatives" if satisfied else "positives"] += 1
        if predicted is None:
            metric[status] += 1
        else:
            metric["wrong"] += predicted[key] != satisfied
        keep = hit and (predicted is None or not predicted[key])
        for label, queued in (("baseline", hit), ("refined", keep)):
            queue = metric[label]
            queue["queued"] += queued
            if satisfied:
                queue["FP" if queued else "TN"] += 1
            else:
                queue["TP" if queued else "FN"] += 1


def _hit(case, spans):
    data = case["source"].encode("utf-8")

    def validate(span):
        _require(type(span) is list and len(span) == 2
                 and all(type(n) is int for n in span), "expected integer span pair")
        lo, hi = span
        _require(0 <= lo < hi <= len(data), "span outside source")
        for offset in span:
            _require(offset == len(data) or data[offset] & 192 != 128,
                     "span splits UTF-8 character")
        return lo, hi

    target = validate([case["start"], case["end"]])
    _require(type(spans) is list, "expected span list")
    found = {validate(span) for span in spans}
    _require(len(found) == len(spans), "duplicate span")
    return target in found


def grade(cases, anchors, results):
    """Return regular state and contract counts, guard outcomes and issue details.

    Spans are half-open UTF-8 byte intervals. Only exact matches count.
    Each summary's cases excludes guards. Metric wrong counts incorrect
    comparisons, while summary wrong counts incorrect complete states.
    """
    _require(type(cases) is list and cases, "expected nonempty cases")
    ids = set()
    for case in cases:
        _mapping(case)
        _require(all(_name(case.get(k)) for k in ("id", "language", "file", "source"))
                 and {"start", "end", "truth"} <= case.keys()
                 and case.get("group") in ("regular", "protection"), "invalid case")
        _require(case["id"] not in ids, "duplicate case id")
        ids.add(case["id"])
    _mapping(anchors, ids)
    hits = {c["id"] for c in cases if _hit(c, anchors[c["id"]])}
    _mapping(results, hits)

    report = dict(total=_summary(), byLanguage={}, byMode={}, issues=[], protections=[])
    for case in cases:
        cid, lang, truth = case["id"], case["language"], case["truth"]
        sql = lang == "sql"
        mode = "row" if sql else case.get("mode")
        if not sql:
            _require(mode in ("shared", "value") and type(case.get("marker")) is int,
                     "invalid mode or marker")
        guard = case["group"] == "protection"
        _require((truth is None) == guard, "invalid truth for group")
        expected = None if guard else _checks(truth, case, sql)
        result = results.get(cid)
        predicted = None
        if cid not in hits:
            status = "misses"
        else:
            predicted = _prediction(result, case, sql)
            if guard:
                status = "answered" if predicted else "passed"
            elif predicted is None:
                status = "unknown"
            else:
                status = "exact" if truth == result["observed"] else "wrong"
        for summary in (report["total"], report["byLanguage"].setdefault(lang, _summary()),
                        report["byMode"].setdefault(mode, _summary())):
            _record(summary, status, expected, predicted)
        detail = dict(id=cid, language=lang, mode=mode, group=case["group"],
                      status=status, reason=result["reason"] if result else None)
        if guard:
            report["protections"].append(detail.copy())
        if status not in ("exact", "passed"):
            report["issues"].append(detail)
    return report
