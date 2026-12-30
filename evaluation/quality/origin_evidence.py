"""A narrow, explicit whole-array requirement over C and C++ declarations."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

from . import (advanced_evidence, catalog, contextual_evidence, equivalent, evidence, origins,
               selected_evidence, size_measure)
from .replay import _check, _json
from evaluation.cwe import inventory
from .structural import _sha

CONTRACT = "pointer-size-instead-of-explicitly-required-whole-array-size"


def extend(folder):
    summary = json.loads((folder / "summary.json").read_bytes())
    _check(summary["reference"] is None and summary["lock"] == origins.manifest(),
           "not a complete origins registration")
    # Do not substitute numeric widths or give a model variant another vote.
    queries, labels = size_measure.freeze()
    frozen = [(q, y) for q, y in zip(queries, labels, strict=True)
              if q["models"] is None and q["policy"] == "ordinary"]
    answers = json.loads(evidence._file(folder, summary, "whole-array.json"))
    plain = json.loads(evidence._file(folder, summary, "size_measure.json"))
    scores = json.loads(evidence._file(folder, summary, "size_measure-score.json"))
    _check(plain["engine"] == summary["engineSha256"] and not plain["baseline"]
           and size_measure.score(labels, plain) == scores, "inconsistent size replay")
    by_id = {r["id"]: r for r in plain["rows"]}
    counts = defaultdict(Counter)
    excluded = Counter()
    seen = set()
    for (q, y), row in zip(frozen, answers, strict=True):
        _check(q["id"] == row["id"] == y["id"], "changed whole-array observation")
        answer = row["fact"]
        raw = by_id[row["id"]]["fact"]
        _check({k: v for k, v in answer.items() if k != "comparison"} == raw,
               "changed underlying shape in whole-array evidence")
        # Require an actual named object with written dimensions.
        # No pointer-intent inference from sizeof syntax or width alone.
        if not y.get("declaredExtents") or y.get("origin") not in {"local", "adjusted-parameter"}:
            excluded["without-written-array"] += 1
            continue
        key = q["file"], q["source"], q["byteOffset"]["start"], q["byteOffset"]["end"]
        _check(key not in seen, "duplicate whole-array vote")
        seen.add(key)
        positive = y["origin"] == "adjusted-parameter"
        _check(y["objectKind"] == ("pointer" if positive else "array"), "changed object label")
        observed = None
        if answer["complete"]:
            _check(size_measure._check(y, raw) == "correct" and raw["values"] == [], "unexpected size answer")
            measured = answer["objectKind"]
            _check(answer["comparison"] == dict(required="whole-array", measured=measured,
                                               matches=measured == "array"), "unverified size requirement")
            observed = measured == "pointer"
        else:
            _check("comparison" not in answer and answer["reasons"], "ambiguous size got a verdict")
        contextual_evidence._record(counts, 467, q["file"], positive, observed, conditional=True)
    _check(len(seen) == 98 and len(frozen) == 156 and len(queries) == 400, "changed size subgroup")
    excluded["profiled-or-boundary"] = len(queries)-len(frozen)
    rows, details = [], {}
    for (code, language), stats in sorted(counts.items()):
        details[language] = stats
        if stats["correctPositive"] and stats["correctNegative"]:
            rows.append(dict(cwe=code, language=language, contract=CONTRACT,
                             **{k: stats[k] for k in ("positive", "negative", "positiveMissed",
                                                       "negativeRetained", "unknown")}))
    return rows, dict(stats=details, excluded=excluded, distinctSelections=len(seen))


def project(*folders):
    _check(len(folders) == 8 and
           len({json.loads((p / "summary.json").read_bytes())["engineSha256"] for p in folders}) == 1,
           "expected eight panels of one engine snapshot")
    earlier, before = selected_evidence.project(*folders[:-1])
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
    for key in (*equivalent.PANELS, "selected", "origins"):
        cli.add_argument(key, type=Path)
    print(_json(write(*vars(cli.parse_args()).values())).decode().strip())
