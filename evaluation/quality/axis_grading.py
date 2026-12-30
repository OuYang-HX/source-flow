"""Compare two sets of annotated paths without parsing or running source."""
from collections import Counter

_ARMS = ("before", "after")
_LINK = ("call", "argument", "formal", "returned")
_COUNTS = ("correct_paths", "extra_paths", "missing_paths")


def _require(ok, field):
    if not ok:
        raise ValueError(f"invalid {field}")


def _keys(obj, keys):
    _require(isinstance(obj, dict) and obj.keys() == set(keys), "mapping keys")


def _list(obj):
    _require(isinstance(obj, list), "list")
    return obj


def _span(pair, boundaries):
    _require(len(_list(pair)) == 2 and all(
        type(n) is int and n in boundaries for n in pair
    ) and pair[0] < pair[1], "UTF-8 span")
    return tuple(pair)


def _paths(routes, boundaries):
    paths = Counter()
    for route in _list(routes):
        _keys(route, ("terminal", "links"))
        terminal = _span(route["terminal"], boundaries)
        chain = []
        for link in _list(route["links"]):
            _keys(link, ("index", *_LINK))
            index = link["index"]
            _require(type(index) is int and index >= 0, "parameter index")
            chain.append((index, *(_span(link[k], boundaries) for k in _LINK)))
        paths[terminal, tuple(chain)] += 1
    return paths


def _summary():
    def group(fields):
        return dict(cases=0, regressions=0, **{
            arm: dict.fromkeys(fields.split(), 0) for arm in _ARMS
        })
    return {
        "regular": group("correct_paths extra_paths missing_paths correct wrong "
                         "unknown missed tp fp tn fn"),
        "protection": group("abstained missed overclaimed"),
    }


def _record(case, points, results):
    for key in ("id", "language", "file", "source"):
        _require(isinstance(case[key], str) and case[key], key)
    group = case["group"]
    _require(group in ("regular", "protection"), "group")
    raw = case["source"].encode("utf-8")
    boundaries = {i for i, byte in enumerate(raw) if byte & 192 != 128}
    boundaries.add(len(raw))
    target = _span([case["start"], case["end"]], boundaries)
    focus = _span(case["focus"], boundaries)
    uid = case["id"]
    located = target in {_span(p, boundaries) for p in _list(points[uid])}
    regular = group == "regular"
    if regular:
        expected = _paths(case["routes"], boundaries)
        positive = any(t == focus for t, _ in expected)
    else:
        _require(case["routes"] is None, "protection routes")
        positive = None
    row = dict(id=uid, language=case["language"], file=case["file"],
               group=group, located=located, positive=positive)
    for arm in _ARMS:
        _require((uid in results[arm]) == located, "located target")
        routes = results[arm].get(uid)
        actual = Counter() if routes is None else _paths(routes, boundaries)
        if not regular:
            status = ("missed" if not located else
                      "abstained" if routes is None else "overclaimed")
            row[arm] = dict(status=status, review=None)
            continue
        status = ("missed" if not located else "unknown" if routes is None else
                  "correct" if actual == expected else "wrong")
        review = located and (routes is None or any(t == focus for t, _ in actual))
        row[arm] = dict(status=status, review=review,
                        correct_paths=sum((expected & actual).values()),
                        extra_paths=sum((actual - expected).values()),
                        missing_paths=sum((expected - actual).values()))
    success = "correct" if regular else "abstained"
    row["regression"] = (row["before"]["status"] == success and
                         row["after"]["status"] != success)
    return row


def _add(summary, row):
    bucket = summary[row["group"]]
    bucket["cases"] += 1
    bucket["regressions"] += int(row["regression"])
    for arm in _ARMS:
        stats = bucket[arm]
        entry = row[arm]
        stats[entry["status"]] += 1
        if row["group"] == "regular":
            for key in _COUNTS:
                stats[key] += entry[key]
            review = entry["review"]
            stats[("t" if review == row["positive"] else "f") +
                  ("p" if review else "n")] += 1


def grade(cases, points, results):
    """Count absent paths even on misses/unknowns. Only None denotes abstention.

    Regression means losing exact correctness or a protection abstention.
    The confusion matrix scores review decisions independently of path accuracy.
    """
    ids = set()
    for case in _list(cases):
        _require(isinstance(case, dict) and
                 set("id language file source start end group focus routes".split())
                 <= case.keys(), "case")
        uid = case["id"]
        _require(isinstance(uid, str) and uid not in ids, "unique id")
        ids.add(uid)
    _keys(points, ids)
    _keys(results, _ARMS)
    for arm in _ARMS:
        _require(isinstance(results[arm], dict) and results[arm].keys() <= ids,
                 "arm keys")
    total, languages, records = _summary(), {}, []
    for case in cases:
        row = _record(case, points, results)
        records.append(row)
        language = row["language"]
        if language not in languages:
            languages[language] = _summary()
        _add(total, row)
        _add(languages[language], row)
    return dict(total=total, languages=languages, records=records)
