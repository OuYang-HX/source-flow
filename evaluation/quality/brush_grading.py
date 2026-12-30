"""Pure scoring for classroom drawing exercises. Source text is never executed."""

MODES = ("enabled", "disabled")
ARMS = ("before", "after")
MISSED = {"returned", "bypassed"}


def require(condition, where):
    if not condition:
        raise ValueError(where)


def keys(value, expected, where):
    require(type(value) is dict and all(type(k) is str for k in value)
            and set(value) == set(expected), where)


def span(start, end, data, where):
    require(type(start) is type(end) is int and 0 <= start < end <= len(data), where)
    for offset in (start, end):
        require(offset == len(data) or data[offset] & 192 != 128, where)


def table(value, where, size=None):
    keys(value, MODES, where)
    for mode in MODES:
        rows = value[mode]
        require(type(rows) is list and len(rows) in (1, 2, 4, 8), where)
        if size is None:
            size = len(rows)
        require(len(rows) == size, where)
        for i, row in enumerate(rows):
            label = f"{where}.{mode}[{i}]"
            require(type(row) is list and len(row) == 3, label)
            action, count, failed = row
            require(type(action) is str and type(count) is int
                    and type(failed) is bool and count >= 0, label)
            if not count:
                require(not failed and (action in MISSED or
                        (mode == "enabled" and action == "earlierStop")), label)
            elif mode == "disabled":
                require(action == "skipped" and not failed, label)
            elif action == "stopped":
                require(count == 1 and failed, label)
            else:
                require(action == "passed" and (not failed or count >= 2), label)
    for i, (on, off) in enumerate(zip(value["enabled"], value["disabled"])):
        if on[0] in MISSED:
            require(on == off, f"{where}.pair[{i}]")
        elif on[0] != "earlierStop":
            require(off[0] == "skipped" and off[1] >= on[1], f"{where}.pair[{i}]")
    return size


def validate(cases, anchors, results):
    require(type(cases) is list and cases, "cases")
    indexed = {}
    for i, case in enumerate(cases):
        label = f"cases[{i}]"
        keys(case, "id language file source start end family group truth".split(), label)
        for field in ("id", "language", "file", "source", "family", "group"):
            require(type(case[field]) is str and case[field].strip(), f"{label}.{field}")
        ident = case["id"]
        require(ident not in indexed and case["language"] == "java", label)
        require(case["group"] in ("regular", "protection"), label)
        data = case["source"].encode()
        span(case["start"], case["end"], data, label)
        if case["group"] == "regular":
            size = table(case["truth"], ident + ".truth")
        else:
            require(case["truth"] is None, label)
            size = None
        indexed[ident] = (case, data, size)

    keys(anchors, indexed, "anchors")
    located = set()
    for ident, hits in anchors.items():
        case, data, _ = indexed[ident]
        label = "anchors." + ident
        require(type(hits) is list, label)
        seen = set()
        for hit in hits:
            require(type(hit) is list and len(hit) == 2, label)
            span(*hit, data, label)
            require(tuple(hit) not in seen, label)
            seen.add(tuple(hit))
            if hit == [case["start"], case["end"]]:
                located.add(ident)

    keys(results, ARMS, "results")
    for arm in ARMS:
        keys(results[arm], located, arm)
        for ident, prediction in results[arm].items():
            if prediction is not None:
                case, data, size = indexed[ident]
                size = table(prediction, arm + "." + ident, size)
                indexed[ident] = (case, data, size)
    return located


def counts():
    return dict(exact=0, wrong=0, unresolved=0, unlocated=0)


def summary():
    return dict(
        regular=0, positive=0, negative=0, located=0,
        protection=0, protection_located=0,
        queues={name: dict(TP=0, FP=0, TN=0, FN=0, sent=0)
                for name in ("syntax", *ARMS)},
        arms={name: dict(cases=counts(), rows={mode: counts() for mode in MODES},
                         protection_pass=0, protection_fail=0) for name in ARMS},
        regressions=0,
    )


def positive(value):
    return any(row[2] for row in value["enabled"])


def grade(cases, anchors, results):
    """Return JSON-ready counts and per-case details. Row indices start at zero.

    Queues and correctness counts cover regular cases only. A regression is
    loss of an exact case or row, loss of protection, or a newly incorrect
    queue decision. Each affected case counts once.
    """
    located = validate(cases, anchors, results)
    overall = summary()
    families = {}
    details = {}
    regressions = {}
    for case in cases:
        ident, family, truth = case["id"], case["family"], case["truth"]
        hit = ident in located
        if family not in families:
            families[family] = summary()
        totals = (overall, families[family])
        detail = details[ident] = dict(family=family, group=case["group"], located=hit)
        losses = []
        predictions = {name: results[name].get(ident) for name in ARMS}
        if truth is None:
            for total in totals:
                total["protection"] += 1
                total["protection_located"] += hit
            for name, pred in predictions.items():
                passed = hit and pred is None
                detail[name] = "unlocated" if not hit else "pass" if passed else "resolved"
                for total in totals:
                    total["arms"][name]["protection_pass" if passed else "protection_fail"] += 1
            if detail["before"] == "pass" and detail["after"] != "pass":
                losses.append("protection")
        else:
            actual = detail["positive"] = positive(truth)
            sent = detail["sent"] = {"syntax": hit}
            for total in totals:
                total["regular"] += 1
                total["located"] += hit
                total["positive" if actual else "negative"] += 1
            for name, pred in predictions.items():
                sent[name] = hit and (pred is None or positive(pred))
                missing = "unresolved" if hit else "unlocated"
                status = missing if pred is None else "exact" if pred == truth else "wrong"
                rows = {}
                errors = []
                detail[name] = dict(status=status, rows=rows, errors=errors)
                for total in totals:
                    total["arms"][name]["cases"][status] += 1
                for mode in MODES:
                    rows[mode] = []
                    for i, expected in enumerate(truth[mode]):
                        got = None if pred is None else pred[mode][i]
                        state = missing if got is None else "exact" if got == expected else "wrong"
                        rows[mode].append(state)
                        if state != "exact":
                            errors.append(dict(mode=mode, index=i, expected=expected, actual=got))
                        for total in totals:
                            total["arms"][name]["rows"][mode][state] += 1
                        if name == "after" and state != "exact" and detail["before"]["rows"][mode][i] == "exact":
                            losses.append(f"{mode}[{i}]")
            for name, flag in sent.items():
                kind = ("T" if flag == actual else "F") + ("P" if flag else "N")
                for total in totals:
                    queue = total["queues"][name]
                    queue[kind] += 1
                    queue["sent"] += flag
            if detail["before"]["status"] == "exact" and detail["after"]["status"] != "exact":
                losses.append("case")
            if sent["before"] == actual != sent["after"]:
                losses.append("queue")
        if losses:
            regressions[ident] = losses
            for total in totals:
                total["regressions"] += 1
    return dict(overall=overall, by_family=families, cases=details, regressions=regressions)
