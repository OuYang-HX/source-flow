"""Cross-check the new classroom call positions and publish only new cells."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

from evaluation.cwe import inventory
from . import (advanced_evidence, catalog, classroom_positions, contextual_evidence, equivalent,
               evidence, numeric_evidence, position_examples as examples, positions)
from .replay import _check, _json
from .structural import _sha


def extend(folder):
    summary = json.loads((folder/"summary.json").read_bytes())
    _check(summary["lock"]==positions.LOCK, "invalid measurement")
    lock = positions.registration()

    def load(name):
        return json.loads(evidence._file(folder,summary,name+".json"))

    queries, labels = examples.freeze()
    plan, rules = examples.population(queries),examples.SELECTORS
    _check(evidence._file(folder,summary,"positions.yml")==classroom_positions.render(rules),
           "changed positional selectors")
    measured,reached = classroom_positions.account(plan,rules,load("positions"))
    registered = lock["frozen"]["examples"]
    panel = summary["panels"]["examples"]
    _check(panel["positions"]==measured and measured["inputs"]==registered["inputs"],
           "inconsistent observations")
    raw = load("examples")
    records = {row["id"]:row for row in raw}
    _check(len(records)==len(raw)==len(queries)==registered["files"],"unexpected question inventory")
    counts, outcomes = defaultdict(Counter),Counter()
    for q,y in zip(queries,labels,strict=True):
        grade,actual = examples.grade(q,y,records.pop(q["id"]))
        if q["id"] not in reached:
            grade,actual = "missing-anchor",None
        outcomes[grade] += 1
        contextual_evidence._record(counts,y["cwe"],q["file"],y["changed"],actual,conditional=True)
    _check(not records and outcomes==panel["grades"],"changed positional decisions")
    rows, groups = [],{}
    for (code,lang),stats in sorted(counts.items()):
        groups.setdefault(str(code),{})[lang] = stats
        if stats["correctPositive"] and stats["correctNegative"] and not stats["wrong"]:
            rows.append(dict(cwe=code,language=lang,contract=examples.NAMES[code],
                             **{k:stats[k] for k in ("positive","negative","positiveMissed",
                                                      "negativeRetained","unknown")}))
    return rows,dict(stats=groups,distinctSelections=len(queries),transport=measured,outcomes=outcomes)


def project(*folders):
    _check(len(folders)==13 and
           len({json.loads((p/"summary.json").read_bytes())["engineSha256"] for p in folders})==1,
           "expected thirteen panels of one engine")
    prior,before = numeric_evidence.project(*folders[:-1])
    added,details = extend(folders[-1])
    rows = sorted(prior+added,key=lambda r:(r["cwe"],r["language"]))
    return rows,dict(coverage=evidence.coverage(rows),previous=before["coverage"],
                     additionalCells=len(added),**details)


def write(*folders):
    rows,metadata = project(*folders)
    out = folders[-1]
    advanced_evidence.save(rows,out/"facts.csv")
    (out/"coverage.json").write_bytes(_json(metadata))
    table,_ = catalog.assemble(out)
    data = catalog.export(table)
    (out/"overview.csv").write_bytes(data)
    census = dict(catalog.summarize(table),csvSha256=_sha(data),evidenceNames=inventory.EVIDENCE)
    (out/"census.json").write_bytes(_json(census))
    return census


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for key in (*equivalent.PANELS,"selected","origins","routes","storage","partitions","numeric","positions"):
        cli.add_argument(key,type=Path)
    print(_json(write(*vars(cli.parse_args()).values())).decode().strip())
