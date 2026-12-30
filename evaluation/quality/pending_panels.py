"""Offline paired-record contract checks on the isolation classroom examples."""
from __future__ import annotations

import hashlib
import json
from itertools import product

from evaluation.quality.isolation_panels import FACTS, SCENARIOS, SNIPPETS
from jstring.review import review
from jstring.review_context import context_json, context_pages


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def _rows(name, code):
    start = code.index("40")
    point = dict(text="40", range=dict(byteOffset=dict(start=start, end=start + 2)))
    return [dict(point, file=name, ruleId=rule, metaVariables=dict(single=dict(X=point)))
            for rule in ("paint", "size")]


def _call(review_fn, case, **options):
    language, changed, facts, scenario = case
    name, code = SNIPPETS[language]
    other = code.replace("+ 2", "- 2") if changed else code

    def files(source, side):
        broken = scenario in (side, "both")
        extra = b"def other(\n" if broken else b"def other():\n    return 7\n"
        return {name: source.encode(), "extra.py": extra}

    stats = {}
    report = review_fn(files(code, "prior"), files(other, "head"), _rows(name, other),
                       before_records=_rows(name, code), captures="X", facts=facts,
                       include_values=True, stats=stats, **options)
    return report, stats


def _check(condition, case, field):
    if not condition:
        raise ValueError(f"{case}: {field} mismatch")


def _context(report, budget):
    return (context_json(report, max_bytes=budget),
            list(context_pages(report, max_bytes=budget)))


def _trial(review_fn, case):
    full, stats = _call(review_fn, case)
    rows = [item for item in full["items"] if item["needsReview"]]
    _check("pendingOnly" not in full and len(rows) == full["summary"]["needsReview"]
           and len(full["items"]) == full["summary"]["total"], case, "default")
    baseline = _canonical([case, full, stats])
    expected = _canonical(dict(full, items=rows, pendingOnly=True))
    pending, counters = _call(review_fn, case, pending_only=True)
    _check(_canonical(pending) == expected, case, "pending report")
    _check(_canonical(counters) == _canonical(stats), case, "stats")
    _check(_canonical([case, full, stats]) == baseline, case, "default mutation")

    # For two pending rows, one byte below the full page forces a split.
    first = context_json(full)
    budget = len(first) - 1 if len(rows) > 1 else len(first)
    contexts = []
    for limit in (65536, budget):
        page, pages = _context(full, limit)
        _check((page, pages) == _context(pending, limit), case, "context bytes")
        _check(page == pages[0] and all(len(p) <= limit for p in pages)
               and sum(len(json.loads(p)["items"]) for p in pages) == len(rows),
               case, "pagination")
        contexts.append([limit, page.decode(), [p.decode() for p in pages]])
    _check(len(rows) < 2 or len(pages) > 1, case, "split")
    return baseline, [case, full, stats, pending, counters, contexts], len(pages)


def run(review_fn=review):
    """Hash canonical JSON lines in language/change/analysis/scenario order."""
    baseline = hashlib.sha256()
    results = hashlib.sha256()
    totals = dict(cases=0, fullItems=0, pendingItems=0, emptyCases=0, splitCases=0,
                  boundedPages=0, statsCases=0)
    for case in product(sorted(SNIPPETS), (False, True), FACTS, SCENARIOS):
        original, record, count = _trial(review_fn, case)
        baseline.update(original + b"\n")
        results.update(_canonical(record) + b"\n")
        _, full, stats, pending, _, _ = record
        totals["cases"] += 1
        totals["fullItems"] += len(full["items"])
        totals["pendingItems"] += len(pending["items"])
        totals["emptyCases"] += not pending["items"]
        totals["splitCases"] += count > 1
        totals["boundedPages"] += count
        totals["statsCases"] += bool(stats)
    _check(totals["cases"] == 264, "panel", "inventory")
    return dict(totals, baselineSha256=baseline.hexdigest(), resultsSha256=results.hexdigest())


def verify(expected, review_fn=review):
    actual = run(review_fn)
    _check(_canonical(actual) == _canonical(expected), "panel", "summary")
    return actual


if __name__ == "__main__":
    print(_canonical(run()).decode())
