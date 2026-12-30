"""Score plain tile records. Source strings serve only as UTF-8 coordinates."""

_CASE = set("id language file source start end group layout truth".split())
_COUNTS = ("shortfall", "surplus", "completeRows", "trailing")
_FLAGS = ("shortfall", "surplus", "trailing", "misses", "any")


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _name(value):
    return type(value) is str and bool(value.strip())


def _mapping(obj, keys):
    _require(type(obj) is dict and all(map(_name, obj)) and obj.keys() == keys,
             f"expected keys {sorted(keys)}")


def _vector(items, size):
    _require(type(items) is list and len(items) == size
             and all(type(v) is int for v in items), f"expected {size} integers")


def _located(case, spans):
    data = case["source"].encode("utf-8")

    def interval(pair):
        _vector(pair, 2)
        lo, hi = pair
        _require(0 <= lo < hi <= len(data), "invalid span")
        for pos in pair:
            _require(pos == len(data) or data[pos] & 192 != 128, "split UTF-8 character")
        return lo, hi

    target = interval([case["start"], case["end"]])
    _require(type(spans) is list, "expected span list")
    seen = {interval(span) for span in spans}
    _require(len(seen) == len(spans), "duplicate span")
    return target in seen


def _layout(layout):
    _mapping(layout, {"width", "rows", "equal"})
    width, rows, pairs = layout["width"], layout["rows"], layout["equal"]
    _require(type(width) is int and 2 <= width <= 6 and
             type(rows) is int and 1 <= rows <= 5, "invalid dimensions")
    _require(type(pairs) is list and 1 <= len(pairs) <= 3, "invalid pair count")
    for n, pair in enumerate(pairs):
        _vector(pair, 2)
        _require(0 <= pair[0] < pair[1] < width and (not n or pairs[n-1] < pair),
                 "invalid or unordered column pair")


def _shape(answer):
    # Predictions can be numerically wrong, including inconsistent counts.
    _mapping(answer, {"values", "misses", *_COUNTS})
    values = answer["values"]
    _require(type(values) is list and all(type(v) is int for v in values),
             "expected integer values")
    _require(all(type(answer[k]) is int for k in _COUNTS), "expected integer counts")
    _require(type(answer["misses"]) is list, "expected list of misses")
    for triple in answer["misses"]:
        _vector(triple, 3)


def _truth(answer, layout):
    _shape(answer)
    values = answer["values"]
    size, width = len(values), layout["width"]
    _require(1 <= size <= 32 and all(0 <= v <= 32767 for v in values), "invalid values")
    delta = width * layout["rows"] - size
    full, rest = divmod(size, width)
    misses = [[r, i, j] for r in range(full) for i, j in layout["equal"]
              if values[r * width + i] != values[r * width + j]]
    _require(answer == dict(values=values, shortfall=max(delta, 0), surplus=max(-delta, 0),
                            completeRows=full, trailing=rest, misses=misses),
             "inconsistent truth")


def _flags(answer):
    flags = {k: answer[k] > 0 for k in ("shortfall", "surplus", "trailing")}
    flags["misses"] = bool(answer["misses"])
    flags["any"] = any(flags.values())
    return flags


def _summary():
    def queue():
        return dict(TP=0, FP=0, TN=0, FN=0, queued=0)

    metrics = {key: dict(positives=0, negatives=0, exact=0, wrong=0, unknown=0,
                         misses=0, baseline=queue(), refined=queue()) for key in _FLAGS}
    return dict(cases=0, exact=0, wrong=0, unknown=0, misses=0, guards=0,
                passed=0, guardMisses=0, answered=0, metrics=metrics)


def _record(summary, detail):
    status = detail["status"]
    if detail["group"] == "protection":
        summary["guards"] += 1
        summary["guardMisses" if status == "misses" else status] += 1
        return
    summary["cases"] += 1
    summary[status] += 1
    for key, positive in detail["expected"].items():
        metric = summary["metrics"][key]
        metric["positives" if positive else "negatives"] += 1
        predicted = detail["predicted"]
        if predicted is None:
            metric[status] += 1
        else:
            metric["exact" if predicted[key] == positive else "wrong"] += 1
        for stage in ("baseline", "refined"):
            queued = detail[stage][key]
            queue = metric[stage]
            queue["queued"] += queued
            if positive:
                queue["TP" if queued else "FN"] += 1
            else:
                queue["FP" if queued else "TN"] += 1


def grade(cases, anchors, results):
    """Count full-answer correctness and independent binary decisions.

    Regular cases alone enter the matrices. A positive means a violation.
    Every located regular case starts queued. Abstentions stay queued.
    A missing location is always a negative queue decision. Only located
    abstentions pass protection cases. Metric exact counts correct flags.
    """
    _require(type(cases) is list and cases, "expected nonempty cases")
    ids = set()
    for case in cases:
        _mapping(case, _CASE)
        _require(all(_name(case[k]) for k in ("id", "language", "file", "source", "group"))
                 and case["group"] in ("regular", "protection"), "invalid metadata")
        _require(case["id"] not in ids, "duplicate id")
        ids.add(case["id"])
        _layout(case["layout"])
        if case["group"] == "regular":
            _truth(case["truth"], case["layout"])
        else:
            _require(case["truth"] is None, "unexpected protection truth")
    _mapping(anchors, ids)
    hits = {c["id"] for c in cases if _located(c, anchors[c["id"]])}
    _mapping(results, hits)

    report = dict(total=_summary(), byLanguage={}, details=[], issues=[], protections=[])
    for case in cases:
        cid, lang, truth = case["id"], case["language"], case["truth"]
        hit, result = cid in hits, results.get(cid)
        if result is not None:
            _shape(result)
        expected = predicted = baseline = refined = None
        status = "misses"
        if truth is None:
            if hit:
                status = "passed" if result is None else "answered"
        else:
            expected = _flags(truth)
            if hit:
                status = "unknown"
                if result is not None:
                    predicted = _flags(result)
                    status = "exact" if result == truth else "wrong"
            baseline = dict.fromkeys(_FLAGS, hit)
            refined = baseline.copy() if predicted is None else predicted.copy()
        detail = dict(id=cid, language=lang, group=case["group"], status=status,
                      located=hit, truth=truth, result=result, expected=expected,
                      predicted=predicted, baseline=baseline, refined=refined)
        _record(report["total"], detail)
        _record(report["byLanguage"].setdefault(lang, _summary()), detail)
        report["details"].append(detail)
        if truth is None:
            report["protections"].append(detail)
        if status not in ("exact", "passed"):
            report["issues"].append(detail)
    return report
