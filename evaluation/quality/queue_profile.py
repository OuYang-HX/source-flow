"""Retrospective queue counts and identification bounds from an inert JSON ledger.

No analyzer, scanner, language frontend, or external source text is needed.
Reason labels are accounting buckets. Bounds never authorize filtering a row.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path

Triple = tuple[int, int, int]
GROUPS = {
    "arithmetic": ("result-range", "possible-wrap", "cast-range"),
    "indexAndLength": ("index-range", "length-range", "array-shape"),
    "unknownAndShape": ("unknown", "shape"),
    "protection": ("multi-site", "length-check"),
}


@dataclass(frozen=True)
class Record:
    """One source of aggregate actions, plus labeled scenario capacities.

    Each triple counts sites for the raw, combined and point-only policies.
    Stabilize the source labels before grouping. No identity belongs here.
    """

    actions: Mapping[str, int]
    positive: tuple[Triple, ...]
    negative: tuple[Triple, ...]


def _check(condition, message):
    if not condition:
        raise ValueError(message)


def _count(n):
    return type(n) is int and n >= 0


def _bounds(sizes, k, total):
    lo = max(0, sum(sizes) - (total - k))
    # Pack into the largest scenarios to touch as few as possible.
    left = lo
    touched = 0
    for space in reversed(sizes):
        if not left:
            break
        touched += 1
        left = max(0, left - space)
    # Conversely, saturate the smallest scenarios to fill as many as possible.
    left = k
    filled = 0
    for space in sizes:
        if space > left:
            break
        left -= space
        filled += 1
    return {
        "any": {"lower": touched, "upper": min(k, len(sizes))},
        "all": {"lower": max(0, len(sizes) - (total - k)), "upper": filled},
        "sites": {"lower": lo, "upper": min(k, sum(sizes))},
    }


def capacity_bounds(capacities: Iterable[int], k: int, total: int) -> dict:
    """Sharp marginal bounds given only total target slots and positive bin sizes.

    Bins outside the supplied sign occupy total - sum(capacities) sites.
    k is the number of retained sites in the chosen set of reasons across
    all signs. Each site occupies exactly one slot.
    """
    sizes = list(capacities)
    _check(all(_count(n) and n for n in sizes), "expected positive retained capacities")
    _check(_count(k) and _count(total) and max(k, sum(sizes)) <= total, "inconsistent site counts")
    return _bounds(sorted(sizes), k, total)


def _action_counts(r):
    keep = Counter()
    drops = 0
    _check(isinstance(r.actions, Mapping), "expected action counts")
    for key, count in r.actions.items():
        _check(isinstance(key, str) and _count(count), "invalid action count")
        kind, _, reason = key.partition(":")
        _check(reason and kind in ("keep", "drop"), "invalid action category")
        if kind == "drop":
            drops += count
        elif count:
            keep[reason] += count
    raw = retained = 0
    for group in (r.positive, r.negative):
        _check(isinstance(group, (tuple, list)), "invalid scenario group")
        for triple in group:
            _check(
                isinstance(triple, (tuple, list)) and len(triple) == 3 and all(map(_count, triple)),
                "expected three nonnegative site counts",
            )
            a, b, c = triple
            _check(c <= b <= a, "point-only, retained and raw capacities disagree")
            raw += a
            retained += b
    _check(sum(keep.values()) == retained and drops == raw - retained, "actions and capacities disagree")
    return keep


def _sign():
    names = (
        "scenarios raw combined pointOnly rawSites combinedSites pointSites singleSite multiSite "
        "oneReason mixedReasons oneReasonSinglePoint lostByPoint partiallyRemoved lostByCombined"
    )
    return {
        "counts": Counter(dict.fromkeys(names.split(), 0)),
        "pointTransitions": Counter(),
        "pointLossBySoleReason": Counter(),
    }


def _update_sign(out, triples, keep):
    counts = out["counts"]
    sizes = []
    for a, b, c in triples:
        counts.update(
            scenarios=1,
            raw=int(a > 0),
            combined=int(b > 0),
            pointOnly=int(c > 0),
            rawSites=a,
            combinedSites=b,
            pointSites=c,
            lostByCombined=int(a > 0 and b == 0),
        )
        if not b:
            continue
        sizes.append(b)
        counts.update(
            singleSite=int(b == 1),
            multiSite=int(b > 1),
            oneReason=int(len(keep) == 1),
            mixedReasons=int(len(keep) > 1),
            oneReasonSinglePoint=int(len(keep) == 1 and b == c == 1),
            lostByPoint=int(c == 0),
            partiallyRemoved=int(0 < c < b),
        )
        if b != c:
            out["pointTransitions"][f"{b}->{c}"] += 1
        if not c and len(keep) == 1:
            out["pointLossBySoleReason"][next(iter(keep))] += 1
    return sorted(sizes)


def _bucket():
    return {"inPureRecords": 0, "singlePointInPureRecords": 0, **_bounds([], 0, 0)}


def _add(bucket, sizes, k, total, direct):
    if k == total and total:
        bucket["inPureRecords"] += len(sizes)
        bucket["singlePointInPureRecords"] += direct
    for key, limits in _bounds(sizes, k, total).items():
        for end, n in limits.items():
            bucket[key][end] += n


def _pair():
    return {"positive": _bucket(), "negative": _bucket()}


def summarize(records: Iterable[Record]) -> dict:
    """Group retained reasons without inferring an action-to-scenario join."""
    signs = {key: _sign() for key in ("positive", "negative")}
    reasons = defaultdict(_pair)
    groups = {key: _pair() for key in GROUPS}
    actions = Counter()
    records_seen = matched = affected = co_lost = 0
    for r in records:
        keep = _action_counts(r)
        records_seen += 1
        total = sum(keep.values())
        actions.update(r.actions)
        gap = sum(b - c for group in (r.positive, r.negative) for _, b, c in group)
        matched += int(gap == sum(keep[key] for key in GROUPS["protection"]))
        if any(b and not c for _, b, c in r.positive):
            affected += 1
            co_lost += sum(b > 0 and c == 0 for _, b, c in r.negative)
        for sign in signs:
            triples = getattr(r, sign)
            sizes = _update_sign(signs[sign], triples, keep)
            direct = sum(b == c == 1 for _, b, c in triples)
            for reason, k in keep.items():
                _add(reasons[reason][sign], sizes, k, total, direct)
            for name, members in GROUPS.items():
                _add(groups[name][sign], sizes, sum(keep[x] for x in members), total, direct)
    return {
        "records": records_seen,
        "scenarios": signs,
        "actions": dict(actions),
        "reasons": dict(reasons),
        "groups": {key: {"members": list(GROUPS[key]), **v} for key, v in groups.items()},
        "pointComparison": {
            "recordsWithMatchingProtectionCount": matched,
            "recordsLosingPositive": affected,
            "negativeLossesInThoseRecords": co_lost,
        },
    }


def _unique(pairs):
    obj = dict(pairs)
    _check(len(obj) == len(pairs), "duplicate JSON key")
    return obj


def _json(raw):
    return json.loads(raw, object_pairs_hook=_unique)


def _sha(data):
    return sha256(data).hexdigest()


def _canonical(value):
    return json.dumps(
        value, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False
    ).encode()


def _history(path, modeled, profile, digests):
    """Only this adapter knows the historical evaluation's supplied sign labels."""
    digest = sha256()
    with path.open("rb") as stream:
        for line in stream:
            digest.update(line)
            item = _json(line)
            _check(type(item["cwe"]) is int, "invalid membership key")
            if item["cwe"] not in modeled:
                continue
            row = item["profiles"][profile]
            scenarios = row["scenarios"]
            _check(isinstance(scenarios, dict) and "bad" in scenarios, "missing historical positive label")
            yield Record(
                row["actions"], (scenarios["bad"],), tuple(v for k, v in scenarios.items() if k != "bad")
            )
    digests[path.name] = digest.hexdigest()


def _verify(summary, profile):
    positive, negative = (summary["scenarios"][name]["counts"] for name in ("positive", "negative"))
    _check(summary["actions"] == profile["actions"], "aggregate actions disagree")
    for section, output in (("overall", "combined"), ("pointOnly", "pointOnly")):
        ref = profile[section]
        _check(
            (ref["methods"], ref["positives"], ref["negatives"])
            == (
                positive["scenarios"] + negative["scenarios"],
                positive["scenarios"],
                negative["scenarios"],
            ),
            "label totals disagree",
        )
        for field, key in (("baseline", "raw"), ("combined", output)):
            pos, neg = positive[key], negative[key]
            sites = "pointSites" if key == "pointOnly" else key + "Sites"
            expected = dict(
                tp=pos,
                fp=neg,
                fn=positive["scenarios"] - pos,
                tn=negative["scenarios"] - neg,
                reviews=pos + neg,
                sites=positive[sites] + negative[sites],
            )
            _check(
                all(_count(ref[field][k]) and ref[field][k] == v for k, v in expected.items()),
                "archived totals disagree",
            )


def _comparison(data, archive):
    """Count paired capacity changes only. Identity columns never enter the result."""
    old, new = (data[k]["combined"] for k in ("before", "after"))
    point_old, point_new = data["direct"]
    _check(
        new == archive["overall"]["combined"] and point_new == archive["pointOnly"]["combined"],
        "paired result disagrees with aggregate",
    )
    counts = Counter()
    sites = reviews = point_sites = point_reviews = 0
    for change in data["changes"]:
        _check(len(change) == 8 and all(map(_count, change[3:])), "invalid paired transition")
        raw, a, b, c, d = change[3:]
        _check(c <= a <= raw and d <= b <= raw, "invalid paired capacities")
        sites += b - a
        reviews += (b > 0) - (a > 0)
        point_sites += d - c
        point_reviews += (d > 0) - (c > 0)
        counts[f"{a}->{b} combined, {c}->{d} point"] += 1
    _check(
        (sites, reviews, point_sites, point_reviews)
        == (
            new["sites"] - old["sites"],
            new["reviews"] - old["reviews"],
            point_new["sites"] - point_old["sites"],
            point_new["reviews"] - point_old["reviews"],
        ),
        "paired changes and totals disagree",
    )
    # A net count alone cannot identify losses when some initial positives were absent.
    lost = new["fn"] if old["fn"] == 0 else None
    return dict(
        beforeNegative=old["fp"],
        afterNegative=new["fp"],
        beforePositive=old["tp"],
        afterPositive=new["tp"],
        changes=counts,
        lostPositive=lost,
    )


def profile(directory: str | Path, name="guarded") -> dict:
    """Read the archived cases and report, checking any available sidecars."""
    directory = Path(directory)
    digests = {}

    def read(filename):
        raw = (directory / filename).read_bytes()
        digests[filename] = _sha(raw)
        return _json(raw)

    report = read("report.json")
    modeled = report["modeled"]
    _check(
        modeled and all(type(n) is int for n in modeled) and len(set(modeled)) == len(modeled),
        "invalid scope in archive report",
    )
    _check(name in report["profiles"], "unknown historical profile")
    archive = report["profiles"][name]
    summary = summarize(_history(directory / "cases.jsonl", set(modeled), name, digests))
    ledger = digests["cases.jsonl"]
    _check(ledger == report["ledgerSha256"], "case ledger digest mismatch")
    _verify(summary, archive)
    sources = {"digests": digests, "modeled": sorted(modeled)}
    if (directory / "trace.json").exists():
        trace = read("trace.json")
        _check(trace["ledgerSha256"] == ledger, "trace uses a different ledger")
        sources.update({k: trace[k] for k in ("engineSha256", "inputSha256", "protocolSha256")})
    pairs = {}
    for key in ("paired", "marginal"):
        if (directory / (key + ".json")).exists():
            data = read(key + ".json")
            identity = data["candidate"] if key == "paired" else data["provider"]["trace"]
            _check(identity["ledgerSha256"] == ledger, "pairing uses a different ledger")
            middle = ["standard", "candidate"] if key == "paired" else ["integer", "scoped"]
            _check(
                data["columns"][3:] == ["raw", *middle, "pointOld", "pointNew"], "unexpected paired columns"
            )
            pairs[key] = _comparison(data["profiles"][name], archive)
    if (directory / "check.json").exists():
        seal = read("check.json")
        _check(seal["trace"]["ledgerSha256"] == ledger, "seal uses a different ledger")
        for fn, digest in digests.items():
            if fn not in ("report.json", "check.json"):
                _check(seal["hashes"][fn] == digest, "sidecar digest mismatch")
    return {
        "schema": 1,
        "profile": name,
        "source": sources,
        "summarySha256": _sha(_canonical(summary)),
        "summary": summary,
        "pairedComparisons": pairs,
        "interpretation": [
            "Scenarios are labeled retrospectively. Each raw, combined and point-only triple counts sites.",
            "any and all bound retained scenarios with at least one or every retained site in the stated set.",
            "sites bounds the number of retained sites in the set. All bounds use combined counts only.",
            "inPureRecords counts retained scenarios in records with all keep reasons inside the set.",
            "singlePointInPureRecords additionally requires exactly one combined and one point-only site.",
            "Bounds are marginal, may overlap, and do not estimate removable scenarios or justify filtering.",
            "Point-only losses describe changes in policy counts. No individual site has been adjudicated.",
            "The two paired comparisons share an endpoint and must not be added.",
        ],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--profile", default="guarded")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    try:
        result = profile(args.directory, args.profile)
    except (KeyError, TypeError, ValueError, OSError) as error:
        parser.error(f"inconsistent or unavailable archive ({error})")
    text = json.dumps(result, indent=2, sort_keys=True, ensure_ascii=True, allow_nan=False) + "\n"
    if args.output is None:
        print(text, end="")
    else:
        with args.output.open("x", encoding="utf-8", newline="\n") as out:
            out.write(text)


if __name__ == "__main__":
    main()
