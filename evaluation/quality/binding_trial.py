"""Paired lexical-availability trial on the unchanged Pylint read inventory."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from jstring import Inspector
from . import unbound_corpus as original

_DEFINITE = {"alert", "clear"}
_FACTS = ("reaching", "initialization", "binding")


def observe(answer, file, span):
    if answer.get("complete") is not True or answer.get("reasons") != [] or answer.get("assumptions"):
        return "unknown"
    at = dict(start=span[0], end=span[1])
    if (answer.get("byteOffset") != at or not any(
            s.get("role") == "read" and s.get("file") == file and s.get("byteOffset") == at
            for s in answer.get("evidence", ()))):
        return "unmatched"
    return {"assigned": "clear", "missing": "alert", "mixed": "alert"}.get(answer.get("status"), "unknown")


def combine(first, second):
    if "error" in (first, second):
        return "error", False
    if first in _DEFINITE:
        if second in _DEFINITE and second != first:
            return "unknown", True
        return first, False
    return (second if second in _DEFINITE else first), False


def _query(view, name, span):
    answer = view.at(name, *span, facts=_FACTS)
    if answer["byteOffset"] != dict(start=span[0], end=span[1]):
        raise ValueError("changed read position")
    data = answer["facts"]
    result = {k: original.observe(data[k], k, span)["decision"] for k in _FACTS[:2]}
    result["binding"] = observe(data["binding"], name, span)
    result["combined"], conflict = combine(result["initialization"], result["binding"])
    return result, conflict


def score(label, decision):
    if decision in {"unknown", "unmatched", "error"}:
        return decision
    if decision not in _DEFINITE:
        raise ValueError("invalid outcome")
    if label == "silent":
        return "extra" if decision == "alert" else "quiet"
    return "hit" if decision == "alert" else "miss"


def run(directory):
    sources, inventory = original.verified(directory)
    checks = {k: original.evaluate(sources, inventory["sites"], k) for k in _FACTS[:2]}
    predictions, views = [], {}
    for site in inventory["sites"]:
        name = site["file"]
        if name not in views:
            views[name] = Inspector({name: sources[name]})
        predictions.append(_query(views[name], name, site["span"]))
    counts = {mode: {k: Counter() for k in ("E0601", "E0606", "silent")} for mode in (*_FACTS, "combined")}
    changes, conflicts = {}, 0
    ledger = []
    for index, (site, (result, conflict)) in enumerate(zip(inventory["sites"], predictions, strict=True)):
        group = site["expected"]
        outcomes = {k: score(group, v) for k, v in result.items()}
        for k, key in outcomes.items():
            if k in checks and checks[k]["rows"][index]["outcome"] != key:
                raise ValueError("single and joint query disagree")
            counts[k][group][key] += 1
        conflicts += int(conflict)
        key = outcomes["initialization"] + " -> " + outcomes["combined"]
        changes.setdefault(group, Counter())[key] += 1
        ledger.append(dict(query=sha256(original.serialize(site).encode()).hexdigest(),
                           group=group, outcomes=outcomes, conflict=conflict))
    for mode, groups in counts.items():
        if {k: v.total() for k, v in groups.items()} != {"E0601": 82, "E0606": 8, "silent": 127}:
            raise ValueError("incomplete lexical trial")
        if any(v["error"] for v in groups.values()):
            raise ValueError("failed lexical query")
    return dict(inventorySha256=original.INVENTORY_HASH, inputSha256=original.INPUT_HASH, schema=1,
                counts=counts, conflicts=conflicts, transitions=changes, rows=ledger)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    print(json.dumps(run(parser.parse_args().directory), sort_keys=True, indent=2))
