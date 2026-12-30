"""Offline method accounting for classroom 111. No scanner or dataset access."""
from collections import Counter
from hashlib import sha256
import json

_DIRECT = {193, 252, 390, 395, 396, 397, 478, 481, 483, 484, 486, 570, 571, 584, 597}
_ABSENT = {253, 482, 681}
_INELIGIBLE = {398, 561, 563}
_ACTIONS = ("retain", "unknown", "exclude")


def _check(ok, message):
    if not ok:
        raise ValueError(message)


def _index(rows, field):
    result = {}
    for row in rows:
        key = row[field]
        _check(type(key) is int and key not in result, f"invalid or duplicate {field}")
        result[key] = row
    return result


def _span(row):
    lo, hi = row["start_byte"], row["end_byte"]
    _check(type(lo) is type(hi) is int and 0 <= lo < hi, "invalid byte range")
    return lo, hi


def _audit(case, record, actions, rule):
    number = case["number"]
    file, = case["files"]
    methods = file["methods"]
    spans = [_span(m) for m in methods]
    _check(all(a[1] <= b[0] for a, b in zip(spans, spans[1:]))
           and record["declarations"] == [list(s) for s in spans], "declaration mismatch")
    variant = case["variant"]
    _check(isinstance(variant, str) and variant.isascii() and variant.isdigit()
           and len(variant) <= 2, "invalid variant")
    hits = record["hits"]
    if rule is None:
        _check(hits is actions is None, "unexpected decisions or hits without rule")
        return
    _check(isinstance(hits, list) and isinstance(actions, list)
           and len(hits) == len(actions), "decision count mismatch")
    owners = [[] for _ in methods]
    seen, sites = set(), []
    for hit, action in zip(hits, actions, strict=True):
        _check(action in _ACTIONS and hit["rule_id"] == rule, "invalid decision or rule")
        lo, hi = _span(hit)
        _check((lo, hi) not in seen, "duplicate position")
        seen.add((lo, hi))
        expected = next((i for i, (a, b) in enumerate(spans) if a <= lo < hi <= b), None)
        idx = hit["method_index"]
        _check(idx is expected is None or type(idx) is int and idx == expected,
               "method_index mismatch")
        if idx is not None:
            owners[idx].append(action)
        sites.append(dict(hit, decision=action))

    states = []
    for i, (method, votes) in enumerate(zip(methods, owners, strict=True)):
        label = method["label"]
        _check(label is None or type(label) is bool, "invalid label")
        counts = Counter(votes)
        row = dict(method, method_index=i, raw=len(votes),
                   **{a: counts[a] for a in _ACTIONS})
        if label is not None:
            kept = bool(counts["retain"] + counts["unknown"])
            row["direct"] = dict(syntax=bool(votes), combined=kept)
            row["fallback"] = dict(syntax=True, combined=not votes or kept)
        states.append(row)
    return dict(number=number, cwe=record["cwe"], family=case["family"] or "<missing>",
                variant=variant, split="calibration" if int(variant) % 3 == 0 else "held",
                methods=states, sites=sites)


def _matrix(rows, mode, stage):
    pairs = [(r["label"], r[mode][stage]) for r in rows]
    counts = Counter(pairs)
    return dict(tp=counts[True, True], tn=counts[False, False],
                fp=counts[False, True], fn=counts[True, False])


def _summary(cases):
    methods = [m for c in cases for m in c["methods"]]
    rows = [m for m in methods if m["label"] is not None]
    sites = [h for c in cases for h in c["sites"]]
    outside = [h for h in sites if h["method_index"] is None]
    result = dict(empty=not cases, cases=len(cases), methods=len(rows),
                  variants=sorted({c["variant"].zfill(2) for c in cases}),
                  positives=sum(m["label"] for m in rows),
                  negatives=sum(not m["label"] for m in rows),
                  zero_hit_methods=sum(not m["raw"] for m in rows),
                  unknown_sites=sum(m["unknown"] for m in rows),
                  unknown_methods=sum(bool(m["unknown"]) for m in rows),
                  audit=dict(total_sites=len(sites), unowned_sites=len(outside),
                             unowned_unknown=sum(h["decision"] == "unknown" for h in outside),
                             unlabeled_methods=len(methods) - len(rows),
                             unlabeled_sites=sum(m["raw"] for m in methods if m["label"] is None),
                             unlabeled_unknown=sum(m["unknown"] for m in methods if m["label"] is None)))
    for mode in ("direct", "fallback"):
        syntax = _matrix(rows, mode, "syntax")
        combined = _matrix(rows, mode, "combined")
        positives = [r[mode] for r in rows if r["label"]]
        result[mode] = dict(syntax=syntax, combined=combined,
                            fn_delta=combined["fn"] - syntax["fn"],
                            added_fn=sum(p["syntax"] and not p["combined"] for p in positives),
                            recovered_fn=sum(not p["syntax"] and p["combined"] for p in positives))
    return result


def _views(cases):
    return {"all": _summary(cases),
            **{s: _summary([c for c in cases if c["split"] == s])
               for s in ("calibration", "held")}}


def grade(registration, captured, decisions):
    """Return JSON-ready counts. Unknown sites remain queued in both policies.

    Fallback sends only originally site-free methods to additional review.
    Unknown totals cover labeled methods. Audit-only sites are counted separately.
    """
    raw = (json.dumps(registration, sort_keys=True, indent=2) + "\n").encode()
    _check(registration["sard"] == 111 and registration["archive_sha256"] == captured["archive_sha256"]
           and sha256(raw).hexdigest() == captured["registration_sha256"], "registration mismatch")
    groups = _index(registration["groups"], "cwe")
    _check(groups.keys() == _DIRECT | _ABSENT | _INELIGIBLE
           and sorted(captured["no_direct_rule"]) == sorted(_ABSENT), "group mismatch")
    rules = _index([r for r in captured["rules"] if r["cwe"] in _DIRECT | _ABSENT], "cwe")
    _check(rules.keys() == _DIRECT and len({r["id"] for r in rules.values()}) == len(_DIRECT),
           "rule coverage mismatch")
    records = _index(captured["cases"], "number")
    _check(len(records) == captured["file_count"] == captured["marker_count"]
           and decisions.keys() == {str(n) for n in records}, "case coverage mismatch")
    _index([c for g in groups.values() for c in g["cases"]], "number")
    cases, absent, rejected, by_code = [], {}, {}, {}
    for code, group in sorted(groups.items()):
        key = str(code)
        eligible = code not in _INELIGIBLE
        _check(group["eligible"] is eligible and bool(group["reasons"]) != eligible,
               "eligibility mismatch")
        labels = [m["label"] for c in group["cases"] for f in c["files"] for m in f["methods"]]
        counts = group["counts"]
        _check((counts["cases"], counts["positive"], counts["negative"], counts["unlabeled"])
               == (len(group["cases"]), labels.count(True), labels.count(False), labels.count(None)),
               "denominator mismatch")
        if not eligible:
            rejected[key] = dict(counts=counts, reasons=group["reasons"])
            continue
        _check(group["cases"], "empty eligible group")
        local = []
        for case in group["cases"]:
            number = case["number"]
            record = records.pop(number, None)
            _check(record and record["cwe"] == code, "missing or misassigned case")
            row = _audit(case, record, decisions[str(number)],
                         rules[code]["id"] if code in _DIRECT else None)
            if row is not None:
                local.append(row)
        if code in _ABSENT:
            absent[key] = dict(counts=counts, reason="no_direct_rule")
        else:
            by_code[key] = _views(local)
            cases.extend(local)
    _check(not records, "extra captured cases")
    return dict(overall=_views(cases), by_cwe=by_code, cases=cases,
                no_direct_rule=absent, ineligible=rejected)
