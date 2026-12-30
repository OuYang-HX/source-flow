"""Check immutable classroom results across typed and public field mapping interfaces."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import tarfile

from evaluation.cwe import inventory
from evaluation.cwe.replay import engine_digest
from . import (advanced_evidence, catalog, equivalent, evidence, mapping_exercises as mapping,
               projection_evidence, projections)
from .replay import _check, _json, _write
from .structural import _save, _sha

FROZEN = projections.RESULTS/"batches"
MAPPING = "25ddedec93602adf27b90001cf939836b7fbe54e1332870937c6f52fb9dfdf86"
POLYGLOT = "c25b9bd0aba21038abc4c0aab3aa869f2da461d3b73308fe5b243d3d1ac51700"


def compare(before,after):
    """Regrade earlier calls and prove all 319 observations stable on both trees."""
    result = projection_evidence.compare(before[:-1],after[:-1])
    _check(result["files"]==310 and all(not v["changed"] for v in result["sites"].values())
           and all(not v["changes"] for v in result["calls"].values()),"earlier site change")
    (a,x),(b,y) = [equivalent._read(r) for r in (before[-1],after[-1])]
    _check((a,b)==(result["before"],result["after"]) and len(x)==9 and x==y,
           "earlier public answers changed")
    result["evidence"]["projections"] = y
    result["files"] += len(y)
    return result


def history():
    path = FROZEN/"transform-pairs.tar.gz"
    _check(_sha(path.read_bytes())==MAPPING,"changed sealed field transfer")
    with tarfile.open(path,"r:gz") as archive:
        def read(name):
            return json.load(archive.extractfile("result/first/"+name+".json"))
        first = read("first")
        _check(all(read(n)==first for n in ("reverse","repeat","reverse-repeat")),
               "different cross-order results")
        report,hits = read("report"),read("hits")
        _check(not any(read("stability").values()) and report["mode"]=="typed" and
               report["manifest"]==read("manifest")==json.loads(_json(mapping.manifest())),
               "changed initial transfer protocol")
        _check(_json(mapping.tally(first,hits))==_json([report["additions"],report["report"]]),
               "different original transfer grade")
    return first,hits,report


def project(packet):
    """Keep structure-only and refusal controls separate from same-shape value pairs."""
    initial,hits,typed = history()
    answers = packet["answers"]
    _check(answers.keys()==initial.keys() and packet["hits"]==hits and
           _json(packet["manifest"])==_json(typed["manifest"]),"different transfer population")
    for key,record in initial.items():
        _check(_json(record)==_json({k:v for k,v in answers[key].items() if k!="scope"}),
               "different public result "+key)
    cells,report = mapping.tally(answers,hits)
    _check(_json((cells,report))==_json((packet["cells"],packet["report"])) and
           cells==typed["additions"] and report["grades"]==typed["report"]["grades"],
           "different grades for the same answers")
    _check(all(not c["positiveMissed"] and c["negative"]==c["negativeRetained"] for c in cells),
           "changed review decisions")
    return cells,dict(cells=len(cells),grades=report["grades"],transport=report["transport"]["totals"])


def assemble(previous,out,reference,additions,classroom,*,public_scores=()):
    """Extend only an intact previous matrix. Never silently replace an existing cell."""
    current,_ = equivalent._read(out)
    earlier,_ = equivalent._read(previous)
    _check(current==earlier and (previous/"facts.csv").read_bytes()==(reference/"facts.csv").read_bytes(),
           "expected the previous matrix at the current engine")
    prior = list(catalog._published(previous).values())
    rows = sorted(prior+additions,key=lambda r:(r["cwe"],r["language"]))
    _check(len({(r["cwe"],r["language"]) for r in rows})==len(rows),"duplicate evidence cell")
    old = catalog._scores(previous)
    _check(old == catalog._scores(reference),"different prior scores")
    scores = list(old.values())+list(public_scores)
    info = dict(previous=evidence.coverage(prior,list(old.values())),coverage=evidence.coverage(rows,scores),
                additionalCells=len(additions),classroom=classroom)
    if scores:
        info["publicScores"] = scores
    advanced_evidence.save(rows,out/"facts.csv")
    _write(out,"coverage",info)
    table,_ = catalog.assemble(out)
    data = catalog.export(table)
    (out/"overview.csv").write_bytes(data)
    census = dict(catalog.summarize(table),csvSha256=_sha(data),evidenceNames=inventory.EVIDENCE)
    _write(out,"census",census)
    return census


def build(previous,out):
    out.mkdir(parents=True)
    engine,times = engine_digest(),{}
    packet = _save(out,"mapping",projections.classroom(mapping,times,"mapping"))
    cells,metrics = project(packet)
    _check(engine==engine_digest(),"changed engine during transfer")
    panels = dict(mapping=metrics)
    header = dict(schema=1,engineSha256=engine,panels=panels,
                  evidence={"mapping.json":_sha((out/"mapping.json").read_bytes())})
    _write(out,"summary",header)
    _write(out,"measurements",times)
    return assemble(previous,out,projections.FROZEN,cells,panels)


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("previous",type=Path)
    cli.add_argument("--out",type=Path,required=True)
    print(_json(build(**vars(cli.parse_args()))).decode().strip())
