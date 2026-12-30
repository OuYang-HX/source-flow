"""Score one supported integer/NULL answer per selected SQL term.

No case-specific rules, parsing, or executable SQL. A missing or unknown answer
stays in the denominator. Public and generated exercises remain separate.
"""
from collections import Counter

ARMS = ("before", "after")


def _require(ok):
    if not ok:
        raise ValueError("inconsistent SQL selection or answer")


def _grade(case, decision):
    if decision is None:
        return "missed"
    _require(type(decision) is dict and decision.get("reason") in {
        "solved", "invalid_input", "invalid_source", "unsupported", "exhausted", "indeterminate"})
    if decision["reason"] != "solved":
        return "refused" if case["guard"] else "unresolved"
    actual = decision["value"]
    _require(actual is None or type(actual) is int)
    expected = case["expected"]
    if case["guard"] or type(actual) is not type(expected) or actual != expected:
        return "wrong"
    return "exact"


def _totals(rows):
    counts = {}
    for arm in ARMS:
        values = Counter(row[arm] for row in rows)
        counts[arm] = {key: values[key] for key in ("exact", "wrong", "unresolved", "missed", "refused")}
        counts[arm]["reasons"] = dict(Counter(row[arm + "Reason"] for row in rows))
        _require(sum(values.values()) == len(rows))
    return dict(counts, total=len(rows),
                newlyExact=sum(r["before"] != "exact" and r["after"] == "exact" for r in rows),
                lostExact=sum(r["before"] == "exact" and r["after"] != "exact" for r in rows),
                newlyWrong=sum(r["before"] != "wrong" and r["after"] == "wrong" for r in rows),
                fixedWrong=sum(r["before"] == "wrong" and r["after"] != "wrong" for r in rows))


def grade(cases, selected, observed):
    ids = {c["id"] for c in cases}
    _require(len(ids) == len(cases) and set(observed) == set(ARMS) and selected <= ids)
    _require(all(set(records) == selected for records in observed.values()))
    rows = []
    for c in cases:
        key = c["id"]
        _require(type(c["guard"]) is bool and (type(c["expected"]) is int or c["expected"] is None))
        _require(c["group"] in {"regular", "protection", "train", "holdout"})
        _require((c["group"] == "protection") == c["guard"])
        result = dict(id=key, group=c["group"], family=c["family"])
        for arm in ARMS:
            decision = observed[arm].get(key)
            _require((key in selected) == (decision is not None))
            result[arm] = _grade(c, decision)
            result[arm + "Reason"] = "missed" if decision is None else decision["reason"]
        rows.append(result)
    totals = {g: _totals([r for r in rows if r["group"] == g])
              for g in ("regular", "protection", "train", "holdout")}
    families = {f: _totals([r for r in rows if r["group"] == "regular" and r["family"] == f])
                for f in sorted({c["family"] for c in cases if c["group"] == "regular"})}
    return dict(total=totals, families=families, cases=rows)
