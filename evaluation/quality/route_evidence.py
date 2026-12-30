"""Account only for exercises with two observed directions and exact anchors."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

from . import (advanced_evidence, catalog, contextual_evidence, equivalent, evidence,
               exception_routes, lifecycle, origin_evidence, route_anchors, routes)
from .replay import _check, _json
from .structural import _sha
from evaluation.cwe import inventory

CONTRACTS = {
    248: "exceptional-exit-under-no-outer-handler-requirement",
    666: "present-before-required-preparation",
    672: "use-after-return-without-another-reservation",
    675: "stamp-single-use-ticket-twice",
    772: "borrowed-lamp-still-held-at-required-return-on-exit",
    1341: "release-same-seat-again-without-another-reservation",
}


def extend(folder):
    summary = json.loads((folder/"summary.json").read_bytes())
    _check(summary["reference"] is None and summary["lock"] == routes.manifest(), "route inventory mismatch")

    def get(name):
        return json.loads(evidence._file(folder, summary, name+".json"))

    measured, reached = route_anchors.account(get("route-anchors"))
    _check(evidence._file(folder, summary, "route-anchors.yml") == route_anchors.render() and
           measured == summary["panels"]["anchors"], "selection totals changed")
    counts, guards, seen = defaultdict(Counter), Counter(), set()

    def add(code, file, source, span, key, positive, result):
        where = file, source, *span
        _check(where not in seen, "duplicate route cell selection")
        seen.add(where)
        if key not in reached:
            guards["missing-anchor"] += 1
            result = None
        # Explicit event identity and the no-outer-handler premise cannot
        # justify suppressing a review without separate environmental proof.
        contextual_evidence._record(counts, code, file, positive, result, conditional=True)

    steps = get("lifecycle")
    queries, labels = lifecycle.cases()
    _check(steps["registration"] == lifecycle.inventory() and Counter(steps["grades"]) ==
           steps["outcomes"] == summary["panels"]["lifecycle"], "changed lifecycle ledger")
    for q, y, r, grade in zip(queries, labels, steps["rows"], steps["grades"], strict=True):
        _check(lifecycle.grade(q, y, r) == grade and grade in {"conditional", "unknown"},
               "invalid event response")
        observed = None if grade == "unknown" else r["fact"]["status"] in {"mixed", "none"}
        add(y["cwe"], q["file"], q["source"], q["span"], q["id"], any(y["violates"]), observed)
    fact = get("exception_routes")
    _check(fact["engineSha256"] == summary["engineSha256"] and not fact["baseline"]
           and fact["inputSha256"] == exception_routes.FROZEN, "changed exception reference")
    ready = sorted(exception_routes.inventory()["rows"], key=lambda t: t["key"])
    for q, row in zip(ready, fact["rows"], strict=True):
        grade = exception_routes.classify(q, row["answer"])
        _check(q["key"] == row["key"] and grade == row["grade"]
               and grade in {"exact", "protected", "missed"}, "changed exit grade")
        if q["expected"] is None:
            guards["exception-boundary"] += 1
            continue
        off = q["selection"]["byteOffset"]
        # A replacing throw is still exceptional completion at this boundary.
        # Counting just the original object would drop these observations.
        observed = row["answer"]["exitsExceptionally"] if grade == "exact" else None
        add(248, q["file"], q["source"], (off["start"], off["end"]), q["key"],
            q["expected"]["completion"] == "throw", observed)
    added, details = [], {}
    for (code, language), stats in sorted(counts.items()):
        details.setdefault(str(code), {})[language] = stats
        if stats["correctPositive"] and stats["correctNegative"]:
            added.append(dict(cwe=code, language=language, contract=CONTRACTS[code],
                              **{k: stats[k] for k in ("positive", "negative", "positiveMissed",
                                                        "negativeRetained", "unknown")}))
    return added, dict(stats=details, controls=guards, distinctSelections=len(seen), transport=measured)


def project(*folders):
    _check(len(folders) == 9 and
           len({json.loads((p/"summary.json").read_bytes())["engineSha256"] for p in folders}) == 1,
           "expected nine panels of one engine snapshot")
    earlier, before = origin_evidence.project(*folders[:-1])
    added, details = extend(folders[-1])
    rows = sorted(earlier+added, key=lambda r: (r["cwe"], r["language"]))
    return rows, dict(coverage=evidence.coverage(rows), previous=before["coverage"],
                      additionalCells=len(added), **details)


def write(*folders):
    rows, metadata = project(*folders)
    out = folders[-1]
    advanced_evidence.save(rows, out/"facts.csv")
    (out/"coverage.json").write_bytes(_json(metadata))
    table, _ = catalog.assemble(out)
    data = catalog.export(table)
    (out/"overview.csv").write_bytes(data)
    census = dict(catalog.summarize(table), csvSha256=_sha(data), evidenceNames=inventory.EVIDENCE)
    (out/"census.json").write_bytes(_json(census))
    return census


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for key in (*equivalent.PANELS, "selected", "origins", "routes"):
        cli.add_argument(key, type=Path)
    print(_json(write(*vars(cli.parse_args()).values())).decode().strip())
