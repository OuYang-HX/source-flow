"""Recheck earlier panels, distinguish changed evidence from changed answers and extend the matrix."""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import tarfile

from evaluation.cwe import inventory
from . import advanced_evidence, call_changes, catalog, equivalent, evidence, finite, projections
from .replay import _check, _json, _write
from .structural import _sha


def _sans_positions(value):
    if isinstance(value,list):
        return [_sans_positions(x) for x in value]
    if isinstance(value,dict):
        return {k:_sans_positions(v) for k,v in value.items() if k!="evidence"}
    return value


def call_delta(left,right,key):
    a,b = left["answers"],right["answers"]
    _check(a.keys()==b.keys(),"changed "+key+" population")
    result = {}
    counts = Counter()
    for label in sorted(a):
        if a[label]==b[label]:
            continue
        positions = _sans_positions(a[label])==_sans_positions(b[label])
        kind = "evidence" if positions else "answer"
        counts[kind] += 1
        result[label] = dict(kind=kind,before=a[label],after=b[label])
    if key=="dispatch":
        _check(left["manifest"]==right["manifest"] and a.keys()==left["grades"].keys()==right["grades"].keys(),
               "changed dispatch groups")
        transitions = Counter(left["grades"][k]+" to "+right["grades"][k] for k in a)
    else:
        _check(left["score"]==right["score"],"changed grade "+key)
        transitions = {"same":len(a)}
    return dict(questions=len(a),changes=counts,transitions=transitions,details=result)


def compare(before,after):
    """Fifteen earlier panels, then call evidence and the 22 finite observations."""
    result = call_changes.compare(before[:-2],after[:-2])
    _check(result["files"]==280 and all(not v["removed"] for v in result["sites"].values()),
           "changed evidence or lost position")
    (a,x),(b,y) = [equivalent._read(root) for root in (before[-2],after[-2])]
    _check((a,b)==(result["before"],result["after"]) and x.keys()==y.keys() and len(x)==8,
           "changed call panel identity")
    result["calls"] = {}
    for name,digest in x.items():
        if name in {"dispatch.json","overload.json","invocation_applicability.json","return_evidence.json"}:
            old,new = [json.loads((root/name).read_bytes()) for root in (before[-2],after[-2])]
            key = name.removesuffix(".json")
            result["calls"][key] = call_delta(old,new,key)
        else:
            _check(y[name]==digest,"changed endpoint observation "+name)
    result["evidence"]["calls"] = y
    (first,old),(last,new) = [equivalent._read(root) for root in (before[-1],after[-1])]
    _check((first,last)==(a,b) and len(old)==22 and old==new,"changed finite observations")
    result["evidence"]["finite"] = new
    result["files"] += len(y)+len(new)
    return result


def historical():
    root = projections.FROZEN
    raw = (root/"history.json.gz").read_bytes()
    _check(_sha(raw)=="d66094659ba8bb5814dbc9f581b25bb6fe8ee2f00bff61676166ec6881cc0a73",
           "changed classroom history")
    previous = json.loads(gzip.decompress(raw))
    for name,trial in previous.items():
        saved = trial["saved"]
        registered = dict(first=trial["answers"],reverse=trial["answers"],hits=trial["hits"],
                          manifest=saved["manifest"],report=saved,stability=saved["stability"],
                          timings=trial["timing"])
        _check(not any(saved["stability"].values()) and
               {n+".json":_sha(_json(r)) for n,r in registered.items()}==trial["hashes"],
               "different historical responses "+name)
    path = root/"type-exercises.tar.gz"
    _check(_sha(path.read_bytes())=="aefd11c62d9979d520c13394f05e42dbd7a86bbf8bb5b42a6fcc9791f2242a30",
           "changed type exercise history")
    with tarfile.open(path,"r:gz") as archive:
        def original(key):
            return json.load(archive.extractfile("result/first/"+key+".json"))
        first = original("first")
        _check(all(first==original(k) for k in ("reverse","repeat","reverse-repeat")) and
               not any(original("stability").values()),"different type repeats")
        previous["types"] = dict(answers=first,hits=original("hits"),saved=original("report"))
    _check(previous.keys()==projections.GROUPS.keys(),"missing historical observations")
    return previous


def extend(folder):
    _,files = equivalent._read(folder)
    originals = historical()
    header = json.loads((folder/"summary.json").read_bytes())
    panels = header["panels"]
    _check({k+".json" for k in panels}==set(files),"different projection inventory")
    rows,totals = [],{}
    for name in projections.GROUPS:
        packet = json.loads(evidence._file(folder,header,name+".json"))
        cells,report = projections.project(name,packet)
        trial = originals[name]
        saved = trial["saved"]
        _check(report==panels[name] and packet["answers"]==trial["answers"] and
               packet["hits"]==trial["hits"] and packet["manifest"]==saved["manifest"] and
               packet["cells"]==saved["additions"] and packet["report"]==saved["report"],
               "inconsistent "+name+" classroom evidence")
        totals[name] = report
        rows.extend(cells)
    return rows,totals


def project(previous,folder):
    a,_ = equivalent._read(previous)
    b,_ = equivalent._read(folder)
    _check(a==b,"expected same-engine replays")
    _check((previous/"facts.csv").read_bytes()==(finite.FROZEN/"facts.csv").read_bytes(),
           "changed previous exercises")
    prior = list(catalog._published(previous).values())
    added,report = extend(folder)
    rows = sorted(prior+added,key=lambda r:(r["cwe"],r["language"]))
    _check(len({(r["cwe"],r["language"]) for r in rows})==len(rows),"repeated evidence cell")
    return rows,dict(previous=evidence.coverage(prior),coverage=evidence.coverage(rows),
                     additionalCells=len(added),classroom=report)


def write(previous,folder):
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
    cli.add_argument("previous",type=Path,help="same-engine finite replay with the previous matrix")
    cli.add_argument("folder",type=Path,help="output of evaluation.quality.projections")
    print(_json(write(**vars(cli.parse_args()))).decode().strip())
