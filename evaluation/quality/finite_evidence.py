"""Keep the previous matrix intact and append only audited, two-sided classroom evidence."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from evaluation.cwe import inventory
from . import advanced_evidence, call_changes, catalog, equivalent, evidence, finite, paths
from .replay import _check, _json, _write
from .structural import _sha


def compare(before, after):
    """Fifteen historic panels plus the eight frozen call records."""
    result = call_changes.compare(before[:-1],after[:-1])
    _check(result["files"]==280 and all(not item["changed"] for item in result["sites"].values()),
           "prior location changes require individual review")
    a,x = equivalent._read(before[-1])
    b,y = equivalent._read(after[-1])
    _check(a==result["before"] and b==result["after"] and x==y and len(x)==8,
           "different call evidence")
    result["evidence"]["calls"] = y
    result["files"] += len(y)
    return result


def extend(folder):
    current,files = equivalent._read(folder)
    _check(current and "input-lock.json" in files and files["input-lock.json"]==finite.INPUT_LOCK,
           "different contract registration")
    summary = json.loads((folder/"summary.json").read_bytes())
    rows,totals = [],{}
    for name in finite.GROUPS:
        packet = json.loads(evidence._file(folder,summary,name+".json"))
        cells,report = finite.project(name,packet)
        metrics = summary["panels"][name]
        _check(len(cells)==metrics["cells"] and report["grades"]==metrics["grades"] and
               report["transport"]["totals"]==metrics["transport"],"inconsistent "+name+" totals")
        _check(all(c["negativeRetained"]==c["negative"] and not c["positiveMissed"] for c in cells),
               "contract-only observation changed a review decision")
        totals[name] = metrics
        rows.extend(cells)
    return rows,totals


def project(previous, folder):
    a,_ = equivalent._read(previous)
    b,_ = equivalent._read(folder)
    _check(a==b,"expected same-engine classroom and previous observations")
    _check((previous/"facts.csv").read_bytes()==(paths.FROZEN/"facts.csv").read_bytes(),
           "changed previous exercises")
    prior = list(catalog._published(previous).values())
    added,report = extend(folder)
    rows = sorted(prior+added,key=lambda r:(r["cwe"],r["language"]))
    _check(len({(r["cwe"],r["language"]) for r in rows})==len(rows),"repeated evidence cell")
    return rows,dict(previous=evidence.coverage(prior),coverage=evidence.coverage(rows),
                     additionalCells=len(added),classroom=report)


def write(previous, folder):
    rows,report = project(previous,folder)
    advanced_evidence.save(rows,folder/"facts.csv")
    _write(folder,"coverage",report)
    table,_ = catalog.assemble(folder)
    data = catalog.export(table)
    (folder/"overview.csv").write_bytes(data)
    census = dict(catalog.summarize(table),csvSha256=_sha(data),evidenceNames=inventory.EVIDENCE)
    _write(folder,"census",census)
    return census


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("previous",type=Path,help="same-engine paths replay including the prior matrix")
    cli.add_argument("folder",type=Path,help="output of evaluation.quality.finite")
    print(_json(write(**vars(cli.parse_args()))).decode().strip())
