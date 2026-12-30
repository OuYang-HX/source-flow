"""Check both conditional directions on distinct ledger exercises."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

from evaluation.cwe import inventory
from . import (advanced_evidence, catalog, classroom_positions, contextual_evidence, equivalent, evidence,
               ledger_examples, partitions, storage_evidence)
from .replay import _check, _json
from .structural import _sha


def extend(folder):
    summary = json.loads((folder/"summary.json").read_bytes())
    _check(summary["reference"] is False and summary["lock"] == partitions.LOCK, "invalid measurement")
    lock = partitions.registration()

    def load(name):
        return json.loads(evidence._file(folder, summary, name+".json"))

    queries, labels = ledger_examples.freeze()
    plan = ledger_examples.population(queries)
    rules = ledger_examples.SELECTORS
    _check(evidence._file(folder, summary, "positions.yml") == classroom_positions.render(rules),
           "inconsistent selectors")
    measured, reached = classroom_positions.account(plan, rules, load("positions"))
    panel = summary["panels"]["examples"]
    _check(panel["positions"] == measured, "inconsistent observations")
    seen, outcomes = set(), Counter()
    counts = defaultdict(Counter)
    for q, y, r in zip(queries, labels, load("examples"), strict=True):
        site = q["file"], q["source"], *q["span"]
        _check(site not in seen, "duplicate observation")
        seen.add(site)
        grade, actual = ledger_examples.judge(q, y, r)
        _check(grade in ("conditional", "unknown"), "unexpected response or invalid proof")
        if q["id"] not in reached:
            grade, actual = "missing-anchor", None
        outcomes[grade] += 1
        contextual_evidence._record(counts, y["cwe"], q["file"], y["status"] != "all", actual, conditional=True)
    _check(outcomes == panel["grades"] and len(seen) == lock["candidate"]["classroom"]["count"],
           "changed exercise population")
    rows, groups = [], {}
    names = ledger_examples.NAMES
    for (code, lang), stats in sorted(counts.items()):
        groups.setdefault(str(code), {})[lang] = stats
        if stats["correctPositive"] and stats["correctNegative"]:
            rows.append(dict(cwe=code, language=lang, contract=names[code],
                             **{k: stats[k] for k in ("positive", "negative", "positiveMissed",
                                                       "negativeRetained", "unknown")}))
    return rows, dict(stats=groups, distinctSelections=len(seen), transport=measured, outcomes=outcomes)


def project(*folders):
    _check(len(folders) == 11 and
           len({json.loads((p/"summary.json").read_bytes())["engineSha256"] for p in folders}) == 1,
           "expected eleven panels of one engine")
    prior, before = storage_evidence.project(*folders[:-1])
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
    for key in (*equivalent.PANELS, "selected", "origins", "routes", "storage", "partitions"):
        cli.add_argument(key, type=Path)
    print(_json(write(*vars(cli.parse_args()).values())).decode().strip())
