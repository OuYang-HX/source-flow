"""Grade inert identity exercises. Source is used only for UTF-8 offsets."""

_CLASSES = ("must", "may", "distinct")
_SIDES = ("before", "after")
_LANGUAGES = ("java", "javascript", "typescript", "tsx", "arkts", "python")
_TEXT = ("id", "language", "file", "source", "left", "right", "group")
_FIELDS = set(_TEXT) | {"start", "end", "truth"}


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _keys(mapping, keys, label):
    _require(type(mapping) is dict and all(type(k) is str for k in mapping)
             and mapping.keys() == keys, "invalid keys in " + label)


def _span(start, end, data, label):
    _require(type(start) is int and type(end) is int
             and 0 <= start < end <= len(data)
             and all(i == len(data) or data[i] & 0xC0 != 0x80
                     for i in (start, end)), "invalid UTF-8 span in " + label)
    return start, end


def _validate(cases, anchors, answers):
    _require(type(cases) is list and cases, "expected nonempty cases list")
    ids = set()
    for row in cases:
        _keys(row, _FIELDS, "case")
        for field in _TEXT:
            value = row[field]
            _require(type(value) is str and value.strip(), "invalid " + field)
            value.encode("utf-8")
        key = row["id"]
        _require(key not in ids, "duplicate id " + key)
        ids.add(key)
        _require(row["language"] in _LANGUAGES, "invalid language for " + key)
        truth = row["truth"]
        _require((row["group"] == "regular" and type(truth) is str and truth in _CLASSES)
                 or (row["group"] == "protection" and truth is None),
                 "invalid group or truth for " + key)

    _keys(anchors, ids, "anchors")
    located = set()
    for row in cases:
        key = row["id"]
        data = row["source"].encode("utf-8")
        target = _span(row["start"], row["end"], data, key)
        _require(type(anchors[key]) is list, "invalid anchors for " + key)
        seen = set()
        for pair in anchors[key]:
            _require(type(pair) is list and len(pair) == 2, "invalid pair for " + key)
            span = _span(*pair, data, key)
            _require(span not in seen, "duplicate anchor for " + key)
            seen.add(span)
        if target in seen:
            located.add(key)

    _keys(answers, set(_SIDES), "answers")
    for side in _SIDES:
        _keys(answers[side], located, side)
        for key, value in answers[side].items():
            _require(type(value) is str and value in _CLASSES + ("unknown",),
                     "invalid answer for " + side + "/" + key)
    return located


def _summary():
    return {
        "regular": {
            side: dict(total=0, exact=0, wrong=0, unknown=0, missed=0,
                       falseMust=0, falseDistinct=0,
                       confusion={t: dict.fromkeys(_CLASSES, 0) for t in _CLASSES})
            for side in _SIDES
        },
        "protection": {
            side: dict(total=0, passed=0, failed=0, asserted=0, missed=0)
            for side in _SIDES
        },
        "queues": {q: dict.fromkeys(("TP", "FP", "FN", "TN"), 0)
                   for q in ("raw", *_SIDES)},
        "regressedIds": [],
        "newErrorIds": [],
    }


def _status(group, truth, answer):
    if answer is None:
        return "missed"
    if group == "protection":
        return "passed" if answer == "unknown" else "asserted"
    if answer == "unknown":
        return "unknown"
    return "exact" if answer == truth else "wrong"


def _record(summary, detail):
    group, truth = detail["group"], detail["truth"]
    for side in _SIDES:
        counts = summary[group][side]
        answer, status = detail[side], detail["status"][side]
        counts["total"] += 1
        counts[status] += 1
        if group == "protection":
            counts["failed"] += int(status != "passed")
        elif answer in _CLASSES:
            counts["confusion"][truth][answer] += 1
            counts["falseMust"] += int(status == "wrong" and answer == "must")
            counts["falseDistinct"] += int(status == "wrong" and answer == "distinct")
    for q, result in detail["queues"].items():
        summary["queues"][q][result] += 1
    before, after = (detail["status"][s] for s in _SIDES)
    if before == "exact" and after != "exact":
        summary["regressedIds"].append(detail["id"])
    if after in ("wrong", "asserted") and before != after:
        summary["newErrorIds"].append(detail["id"])


def grade(cases, anchors, answers):
    """Return overall and per-language counts, plus ordered item outcomes.

    Confusion rows are truths and columns are definite predictions. Only
    regular items have binary labels. Raw review includes every located
    item, and each subsequent queue excludes its own distinct predictions.
    """
    located = _validate(cases, anchors, answers)
    total, languages, details = _summary(), {}, []
    for row in cases:
        key, lang = row["id"], row["language"]
        if lang not in languages:
            languages[lang] = _summary()
        detail = {f: row[f] for f in ("id", "language", "group", "truth")}
        detail.update(located=key in located, status={}, queues={})
        for side in _SIDES:
            answer = answers[side].get(key)
            detail[side] = answer
            detail["status"][side] = _status(row["group"], row["truth"], answer)
        if row["group"] == "regular":
            positive = row["truth"] in ("must", "may")
            for q in ("raw", *_SIDES):
                sent = detail["located"] and detail.get(q) != "distinct"
                detail["queues"][q] = ("T" if sent == positive else "F") + ("P" if sent else "N")
        _record(total, detail)
        _record(languages[lang], detail)
        details.append(detail)
    return dict(total=total, byLanguage=languages, details=details)
