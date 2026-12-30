"""Grade observations against a supplied four-row truth table, without reading source."""

from collections import Counter

_PHASES = ("before", "after")


def _counts():
    def group(keys):
        return dict(cases=0, regressions=0,
                    **{phase: dict.fromkeys(keys.split(), 0) for phase in _PHASES})

    return {
        "regular": group("exact wrong unknown missed TP FP TN FN"),
        "protection": group("refused overclaimed missed"),
    }


def _expected(case):
    allowed = set(case["contract"]["allowed"])
    counts = Counter((row["state"], row["condition"])
                     for row in case["rows"] if row is not None)
    support = [
        dict(before=state, condition=condition, matches=(state in allowed) == condition,
             supportCount=count)
        for (state, condition), count in sorted(counts.items())
    ]
    hits = sum(pair["matches"] for pair in support)
    if not support:
        status = "unreachable"
    elif hits == len(support):
        status = "all"
    elif hits:
        status = "mixed"
    else:
        status = "none"
    return dict(status=status, reachedInputs=counts.total(), support=support)


def _exact(obs, expected, rows):
    if not isinstance(obs, dict) or obs.get("status") != expected["status"]:
        return False
    reached = obs.get("reachedInputs")
    if type(reached) is not int or reached != expected["reachedInputs"]:
        return False
    remaining = {(p["before"], p["condition"]): p for p in expected["support"]}
    witnesses = obs.get("witnesses")
    if not isinstance(witnesses, list) or len(witnesses) != len(remaining):
        return False
    for witness in witnesses:
        if not isinstance(witness, dict):
            return False
        bits = witness.get("inputs")
        if not isinstance(bits, list) or len(bits) != 2 or any(type(b) is not bool for b in bits):
            return False
        row = rows[2 * bits[0] + bits[1]]
        if row is None or witness.get("repeated") is not False:
            return False
        pair = remaining.pop((row["state"], row["condition"]), None)
        if pair is None:
            return False
        # Python considers False == 0 and True == 1. Require the JSON types too.
        for key, value in pair.items():
            actual = witness.get(key)
            if type(actual) is not type(value) or actual != value:
                return False
    return not remaining


def _assess(located, obs, expected, rows):
    if not located:
        return dict(outcome="missed", review=False)
    status = obs.get("status") if isinstance(obs, dict) else None
    review = status not in ("all", "unreachable")
    if expected is None:
        return dict(outcome="refused" if obs is None else "overclaimed", review=review)
    if obs is None:
        return dict(outcome="unknown", review=True)
    outcome = "exact" if _exact(obs, expected, rows) else "wrong"
    return dict(outcome=outcome, review=review)


def _add(group, record):
    group["cases"] += 1
    group["regressions"] += int(record["regression"])
    for phase in _PHASES:
        result = record[phase]
        group[phase][result["outcome"]] += 1
        if record["positive"] is not None:
            review = result["review"]
            label = ("T" if review == record["positive"] else "F") + ("P" if review else "N")
            group[phase][label] += 1


def grade(cases, points, results):
    """Return JSON-ready overall and per-language counts plus records in case order."""
    total, languages, records = _counts(), {}, []
    for case in cases:
        key, language, group = case["id"], case["language"], case["group"]
        located = any(
            isinstance(span, (list, tuple)) and len(span) == 2
            and all(type(x) is int for x in span)
            and tuple(span) == (case["start"], case["end"])
            for span in points.get(key, ())
        )
        expected = _expected(case) if group == "regular" else None
        positive = None if expected is None else expected["status"] in ("none", "mixed")
        record = dict(id=key, language=language, group=group, located=located,
                      positive=positive, expected=expected)
        for phase in _PHASES:
            record[phase] = _assess(located, results[phase].get(key), expected, case["rows"])
        correct = "exact" if group == "regular" else "refused"
        record["regression"] = (record["before"]["outcome"] == correct
                                and record["after"]["outcome"] != correct)
        records.append(record)
        if language not in languages:
            languages[language] = _counts()
        _add(total[group], record)
        _add(languages[language][group], record)
    return dict(total=total, languages=languages, records=records)
