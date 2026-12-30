"""Grade nested drawing loop predictions without inspecting any program text."""

import re

UNKNOWN = ("unsupported", "exhausted", "indeterminate")


def _check(condition, where):
    if not condition:
        raise ValueError(where)


def _nat(value):
    return type(value) is int and value >= 0


def _span(start, end):
    return _nat(start) and _nat(end) and start < end


def _index(cases, anchors, results):
    _check(type(cases) is list and cases, "expected nonempty cases list")
    index = {}
    for i, case in enumerate(cases):
        _check(type(case) is dict, f"case {i}")
        key = case.get("id")
        _check(type(key) is str and key.strip() and key not in index,
               f"missing or duplicate id at {i}")
        lang = case.get("language")
        _check(type(lang) is str and lang.strip(), f"{key}: language")
        _check(_span(case.get("start"), case.get("end")), f"{key}: span")
        _check(_nat(case.get("nMax")) and _nat(case.get("maximum")), f"{key}: bounds")
        _check("counts" in case and case.get("group") in ("regular", "protection"),
               f"{key}: group or counts")
        counts = case["counts"]
        if case["group"] == "regular":
            _check(type(counts) is list and len(counts) == case["nMax"] + 1
                   and all(map(_nat, counts)), f"{key}: counts")
        else:
            _check(counts is None, f"{key}: protection counts")
        index[key] = case

    _check(type(anchors) is dict and anchors.keys() == index.keys(), "anchor ids")
    hits = set()
    for key, spans in anchors.items():
        _check(type(spans) is list, f"{key}: anchors")
        seen = set()
        for span in spans:
            _check(type(span) is list and len(span) == 2 and _span(*span)
                   and tuple(span) not in seen, f"{key}: invalid or duplicate anchor")
            seen.add(tuple(span))
        if (index[key]["start"], index[key]["end"]) in seen:
            hits.add(key)
    _check(type(results) is dict and results.keys() == hits, "result ids")
    return index


def _validate(row, maximum, where):
    _check(type(row) is dict, where)
    if row.get("reason") in UNKNOWN:
        _check(row.keys() == {"reason"}, where)
        return
    _check(row.keys() == {"reason", "count", "comparison"}
           and row["reason"] == "solved", where)
    count = row["count"]
    _check(type(count) is str and re.fullmatch(r"0|[1-9][0-9]*", count), where)
    limit = str(maximum)
    exceeds = (len(count), count) > (len(limit), limit)
    _check(row["comparison"] == ("exceeded" if exceeds else "within"),
           f"{where}: inconsistent comparison")


def _empty():
    regular = dict.fromkeys(
        "cases allCorrect rows hits misses positives negatives countCorrect countWrong "
        "comparisonCorrect comparisonWrong unknown".split(), 0)
    for name in ("baseline", "refined"):
        regular[name] = dict.fromkeys(("TP", "FP", "TN", "FN", "queued"), 0)
    protection = dict.fromkeys(
        "cases passed rows hits misses rejected solved".split(), 0)
    return {"regular": regular, "protection": protection}


def _queue(stats, queued, positive):
    stats["queued"] += int(queued)
    stats[("TP" if positive else "FP") if queued else ("FN" if positive else "TN")] += 1


def grade(cases, anchors, results):
    """Require an anchor list per case, including [] for no detections.

    Hits and misses count rows. A regular case needs every exact count to earn
    allCorrect. Protection requires a hit and an abstention at every n.
    """
    index = _index(cases, anchors, results)
    total = _empty()
    languages = {lang: _empty() for lang in sorted({c["language"] for c in cases})}
    issues, protection = [], []
    for key in sorted(index):
        case = index[key]
        lang, group = case["language"], case["group"]
        size = case["nMax"] + 1
        hit = key in results
        rows = results.get(key)
        if hit:
            _check(type(rows) is list and len(rows) == size, f"{key}: result length")
        else:
            issues.append(dict(id=key, language=lang, group=group, reason="miss",
                               target=[case["start"], case["end"]],
                               anchors=sorted(anchors[key]), rows=size))
        pair = total[group], languages[lang][group]
        for stats in pair:
            stats["cases"] += 1
            stats["rows"] += size
            stats["hits" if hit else "misses"] += size
        passed = hit
        rejected = 0
        if group == "protection" and not hit:
            protection.append(dict(id=key, language=lang, passed=False, rejected=0, rows=size))
            continue
        for n in range(size):
            row = rows[n] if hit else None
            if hit:
                _validate(row, case["maximum"], f"{key}[{n}]")
            solved = hit and row["reason"] == "solved"
            if group == "protection":
                if solved:
                    passed = False
                    issues.append(dict(id=key, language=lang, group=group, n=n,
                                       reason="unexpected_answer", prediction=row))
                else:
                    rejected += 1
                for stats in pair:
                    stats["solved" if solved else "rejected"] += 1
                continue

            truth = case["counts"][n]
            positive = truth > case["maximum"]
            exact = solved and row["count"] == str(truth)
            decision = solved and (row["comparison"] == "exceeded") == positive
            passed = passed and exact
            if hit and not exact:
                issues.append(dict(id=key, language=lang, group=group, n=n,
                                   reason="wrong_count" if solved else row["reason"],
                                   expected=str(truth), maximum=case["maximum"],
                                   comparisonCorrect=decision, prediction=row))
            for stats in pair:
                stats["positives" if positive else "negatives"] += 1
                _queue(stats["baseline"], hit, positive)
                _queue(stats["refined"], hit and (not solved or row["comparison"] == "exceeded"),
                       positive)
                if solved:
                    stats["countCorrect" if exact else "countWrong"] += 1
                    stats["comparisonCorrect" if decision else "comparisonWrong"] += 1
                elif hit:
                    stats["unknown"] += 1

        if group == "protection":
            protection.append(dict(id=key, language=lang, passed=passed,
                                   rejected=rejected, rows=size))
        if passed:
            for stats in pair:
                stats["passed" if group == "protection" else "allCorrect"] += 1
    return dict(total=total, byLanguage=languages, issues=issues, protection=protection)
