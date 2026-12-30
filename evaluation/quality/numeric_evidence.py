"""Reconcile argument domains separately from code and language observations."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

from evaluation.cwe import inventory
from . import (advanced_evidence, catalog, classroom_positions, contextual_evidence, equivalent, evidence,
               coercion_examples, numeric, partition_evidence)
from .replay import _check, _json
from .structural import _sha


def extend(folder):
    summary = json.loads((folder/"summary.json").read_bytes())
    _check(summary["lock"] == numeric.LOCK, "invalid measurement")
    lock = numeric.registration()

    def load(name):
        return json.loads(evidence._file(folder, summary, name+".json"))

    queries, labels = coercion_examples.freeze()
    plan = coercion_examples.population(queries)
    rules = coercion_examples.SELECTORS
    _check(evidence._file(folder, summary, "positions.yml") == classroom_positions.render(rules),
           "inconsistent selectors")
    measured, reached = classroom_positions.account(plan, rules, load("positions"))
    panel = summary["panels"]["examples"]
    _check(panel["positions"] == measured, "inconsistent observations")
    seen, locations, outcomes = set(), set(), Counter()
    counts = defaultdict(Counter)
    for q, y, r in zip(queries, labels, load("examples"), strict=True):
        site = numeric.source_key(q)
        locations.add(site)
        query = site, _sha(_json(q["contract"])), q["span"]["start"], q["span"]["end"]
        _check(query not in seen, "duplicate observation and input domain")
        seen.add(query)
        grade, actual = coercion_examples.grade(q, y, r)
        _check(grade in ("conditional", "unknown"), "unexpected response or invalid proof")
        if site not in reached:
            grade, actual = "missing-anchor", None
        outcomes[grade] += 1
        contextual_evidence._record(counts, y["cwe"], q["file"], y["changed"], actual, conditional=True)
    _check(outcomes == panel["grades"] and len(seen) == lock["coercion"]["cases"]
           and len(locations) == lock["coercion"]["sources"],
           "changed exercise population")
    rows, groups = [], {}
    names = coercion_examples.NAMES
    for (code, lang), stats in sorted(counts.items()):
        groups.setdefault(str(code), {})[lang] = stats
        if stats["correctPositive"] and stats["correctNegative"]:
            rows.append(dict(cwe=code, language=lang, contract=names[code],
                             **{k: stats[k] for k in ("positive", "negative", "positiveMissed",
                                                       "negativeRetained", "unknown")}))
    return rows, dict(stats=groups, distinctSelections=len(locations), requests=len(seen), transport=measured, outcomes=outcomes)


def project(*folders):
    _check(len(folders) == 12 and
           len({json.loads((p/"summary.json").read_bytes())["engineSha256"] for p in folders}) == 1,
           "expected twelve panels of one engine")
    prior, before = partition_evidence.project(*folders[:-1])
    added, details = extend(folders[-1])
    rows = sorted(prior+added, key=lambda r: (r["cwe"], r["language"]))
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
    for key in (*equivalent.PANELS, "selected", "origins", "routes", "storage", "partitions", "numeric"):
        cli.add_argument(key, type=Path)
    print(_json(write(*vars(cli.parse_args()).values())).decode().strip())
