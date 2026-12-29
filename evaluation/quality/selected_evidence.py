"""Deduplicated two-sided contracts, subordinate to exact-site classroom grades."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

from . import advanced_evidence, contextual_evidence, evidence, portable_evidence, selected
from .replay import _check, _json
from .selected import order, origins, text

CONTRACTS = {
    187: "partial-match-instead-of-required-full-text-equality",
    683: portable_evidence.CONTRACTS[683],
    696: "target-reached-without-required-earlier-statement-on-a-cfg-path",
}


class _Counts:
    def __init__(self):
        self.seen = set()
        self.counts = defaultdict(Counter)
        self.excluded = Counter()

    def add(self, cwe, file, source, span, expected, observed):
        identity = (file, source, *span)
        _check(identity not in self.seen, "duplicate selected observation")
        self.seen.add(identity)
        # A policy is required to interpret any of these observations. The
        # default review retains such positions, including negative controls.
        contextual_evidence._record(self.counts, cwe, file, expected, observed, conditional=True)

    def comparisons(self, packet):
        queries = sorted(text.frozen(), key=lambda x: x["key"])
        for query, row in zip(queries, packet["rows"], strict=True):
            _check((query["key"], query["language"], query["group"]) ==
                   (row["key"], row["language"], row["group"]), "changed comparison selection")
            grade = text.classify(query, row["answer"])
            _check(grade == row["grade"] and grade in {"matched", "protected", "missed"},
                   "invalid comparison evidence")
            label = query["expected"]
            if label is None or label["decision"] == "missed-whole":
                self.excluded["comparison/" + ("protected" if label is None else "opposite-direction")] += 1
                continue
            got = None
            if grade == "matched":
                fact = row["answer"]["contracted"]
                got = fact["match"] and not fact["fullEqual"]
                _check(got == (fact["comparison"]["status"] == "partial-match"),
                       "inconsistent full-text judgment")
            self.add(187, query["file"], query["source"], query["span"], label["decision"] == "partial-match", got)

    def calls(self, packet):
        queries = origins.cases()
        _check(origins.inventory(queries) == packet["inventory"], "changed argument inventory")
        for q, row in zip(queries, packet["rows"], strict=True):
            _check(row["key"] == q["key"] and row["language"] == q["language"], "changed positional call")
            for key in ("plain", "contract"):
                grade = origins.score(q, row[key], key == "contract")[0]
                _check(grade == row[key+"Grade"] and grade in {"matched", "partial", "abstained", "missed"},
                       "invalid argument evidence")
            if q["verdict"] not in {"matched", "permuted"}:
                self.excluded["call/" + q["verdict"]] += 1
                continue
            verdict = row["contract"]["verdict"]
            _check(verdict in {q["verdict"], "unknown"}, "wrong positional answer")
            pos = q["call"]["byteOffset"]
            self.add(683, q["file"], _json(q["sources"]), (pos["start"], pos["end"]),
                     q["verdict"] == "permuted", None if verdict == "unknown" else verdict == "permuted")

    def before(self, packet, grades):
        queries, labels = selected._pair(order)
        _check(not packet["baseline"] and order.score(labels, packet) == grades, "changed event scoring")
        for q, label, row in zip(queries, labels, packet["rows"], strict=True):
            _check(q["id"] == label["id"] == row["id"] and order._check(label, row) in {"correct", "unresolved"},
                   "invalid order evidence")
            expected = label["status"]
            if expected in {"unreachable", "unknown"}:
                self.excluded["order/" + expected] += 1
                continue
            if q["a"] == q["b"]:
                # Earlier iterations of a single statement test repeat visits,
                # not the relative order of two different behaviours.
                self.excluded["order/self"] += 1
                continue
            status = row["answer"]["status"]
            _check(q["policy"] == "bound" and expected in {"none", "mixed", "all"}
                   and status in {expected, "unknown"}, "invalid event contract")
            self.add(696, q["file"], q["source"], q["b"], expected != "all",
                     None if status == "unknown" else status != "all")


def extend(folder):
    summary = json.loads((folder/"summary.json").read_bytes())
    lock = selected.manifest()
    _check(summary["lock"] == selected.LOCK and summary["llvm"]["protocol"] == selected.CPP_LOCK,
           "changed selected evidence protocol")

    def read(key):
        return json.loads(evidence._file(folder, summary, key+".json"))

    facts = _Counts()
    facts.comparisons(read("text_comparison"))
    facts.calls(read("positional_origins"))
    facts.before(read("event_order"), read("event_order-score"))
    for key, entry in lock["primary"].items():
        if key not in {"text_comparison", "positional_origins", "event_order"}:
            facts.excluded["other/" + key] += entry["sites"]
    _check(sum(facts.excluded.values()) + len(facts.seen) == summary["primarySites"] ==
           sum(m["sites"] for m in lock["primary"].values()), "lost primary observations")
    rows, details = [], {}
    for (code, grammar), counts in sorted(facts.counts.items()):
        details.setdefault(code, {})[grammar] = counts
        if counts["correctPositive"] and counts["correctNegative"]:
            rows.append(dict(cwe=code, language=grammar, contract=CONTRACTS[code],
                             **{k: counts[k] for k in ("positive", "negative", "positiveMissed",
                                                       "negativeRetained", "unknown")}))
    return rows, dict(stats=details, excluded=facts.excluded, distinctSelections=len(facts.seen))


def project(first, advanced, contextual, lexical, structural, portable, current):
    folders = first, advanced, contextual, lexical, structural, portable, current
    _check(len({json.loads((d/"summary.json").read_bytes())["engineSha256"] for d in folders}) == 1,
           "mismatched engine digests")
    old, before = portable_evidence.project(*folders[:-1])
    added, details = extend(current)
    rows = sorted(old + added, key=lambda r: (r["cwe"], r["language"]))
    return rows, dict(coverage=evidence.coverage(rows), previous=before["coverage"],
                      additionalCells=len(added), **details)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    keys = ("first", "advanced", "contextual", "lexical", "structural", "portable", "current")
    for name in keys:
        cli.add_argument(name, type=Path)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    rows, report = project(*(getattr(args, k) for k in keys))
    advanced_evidence.save(rows, args.out)
    print(_json(report).decode().strip())
