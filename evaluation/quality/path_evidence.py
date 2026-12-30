"""Add two-sided declaration exercises. Preserve every original syntax and scored cell."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from evaluation.cwe import inventory
from . import (advanced_evidence, catalog, classroom_positions, equivalent, evidence, path_examples,
               paths, position_evidence, replay_compare)
from .replay import _check,_json
from .structural import _sha


def extend(folder):
    summary = json.loads((folder/"summary.json").read_bytes())
    _check(summary["lock"]==paths.LOCK,"changed path registration")
    registered = paths.registration()["frozen"]["examples"]
    _check(evidence._file(folder,summary,"anchors.yml")==classroom_positions.render(path_examples.SELECTORS),
           "changed syntax anchors")
    def read(key):
        return json.loads(evidence._file(folder,summary,key+".json"))
    rows,details = path_examples.tally(read("examples"),read("anchors"),read("components"))
    _check(details==summary["panels"]["examples"],"changed declaration totals")
    _check(all(details["transport"][key]==registered[key] for key in ("inputs","selectors","files","anchors")),
           "changed declaration questions")
    return rows, details


def project(*folders):
    _check(len(folders)==14 and
           len({json.loads((p/"summary.json").read_bytes())["engineSha256"] for p in folders})==1,
           "expected fourteen panels of one engine")
    prior,before = position_evidence.project(*folders[:-1])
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


def compare(before,after):
    """Recheck the older results, including the unmodified position and relation files."""
    _check(len(before)==len(after)==14,"expected previous evidence and two language panels")
    report = replay_compare.compare(before[:-2],after[:-2])
    for key,a,b in zip(("relations","positions"),before[-2:],after[-2:],strict=True):
        first, old = equivalent._read(a)
        last, new = equivalent._read(b)
        _check(first==report["before"] and last==report["after"] and old.keys()==new.keys(),
               "different observation sets")
        changes = {}
        for name in sorted(old):
            if old[name]==new[name]:
                continue
            left, fields = replay_compare._normalize(a,name,first)
            right, second = replay_compare._normalize(b,name,last)
            _check(fields==second and _json(left)==_json(right),"changed evidence "+name)
            changes[name] = dict(fields=fields,before=old[name])
        report["normalized"][key] = changes
        report["evidence"][key] = new
        report["files"] += len(new)
    return report


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for key in (*equivalent.PANELS,"selected","origins","routes","storage","partitions","numeric","positions","paths"):
        cli.add_argument(key,type=Path)
    print(_json(write(*vars(cli.parse_args()).values())).decode().strip())
