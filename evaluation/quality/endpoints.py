"""Reproduce the pre-registered positional budget experiment without loading example code."""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
import tarfile

from . import argument_sources, endpoint_builder as builder, endpoint_score as scorer
from .replay import _check
from .structural import _sha

ROOT = Path(__file__).resolve().parent
FOLDER = ROOT/"results"/"argument_budget"
REGISTERED = "bd4ce412576cdd4d41e541a9c916ffda987539e7d86bc990ea47997060aacbfa"
ARCHIVES = {"repeat-delta":"acfb1650c0b75640aa5be5af8cab6885ed97f8f0785c649603bf89cf357e45e7",
            "protocol":"a74dc8af0e8c379352e84e2523aef77a507c25f1f4c0c244fe299d7e7e63c69a",
            "raw":"c69e9f647994e7e1bd14534f71998d2232dbcb4bf15c3edba16bf73b6abaef76"}


def archive(group, names):
    """Read named regular files into memory. Never extract or execute an archived script."""
    raw = (FOLDER/("argument-budget-"+group+".tar.gz")).read_bytes()
    _check(_sha(raw)==ARCHIVES[group],"different argument budget archive")
    results = {}
    with tarfile.open(fileobj=BytesIO(raw),mode="r|gz") as source:
        for entry in source:
            key = entry.name.removeprefix("./")
            if key in names:
                _check(entry.isfile() and key not in results, "invalid archived file")
                results[key] = source.extractfile(entry).read()
    _check(results.keys()==set(names),"incomplete argument budget archive")
    return results


def registration():
    fixed = archive("protocol",{"protocols/open.json","independent.py","scoring.py"})
    lock = json.loads(fixed["protocols/open.json"])
    score = (ROOT/"endpoint_score.py").read_text(encoding="utf-8").replace(
        "from .endpoint_builder import", "from independent import")
    _check(fixed["scoring.py"]==score.encode() and _sha(fixed["scoring.py"])==lock["scorer"],
           "different argument rubric")
    _check(fixed["independent.py"]==(ROOT/"endpoint_builder.py").read_text(encoding="utf-8").encode(),
           "different argument generator")
    data = builder.ledger()
    _check(builder.digest(data)==lock["ledger"]==REGISTERED and
           lock["option"]==dict(literal_endpoints=True),"changed endpoint protocol")
    return data


def initial(data, *, audit=True):
    keys = ["before","after","literal"] if audit else ["before"]
    steps = ["forward","reverse","score"] if audit else ["forward"]
    records = archive("raw",{f"first/{k}/{s}.json" for k in keys for s in steps})
    totals = {}
    saved = None
    for k in keys:
        rows = json.loads(records[f"first/{k}/forward.json"])
        if audit:
            other = json.loads(records[f"first/{k}/reverse.json"])
            report = json.loads(records[f"first/{k}/score.json"])
            _check(rows.keys()==other.keys() and all(other[i]["stable"] and
                   v["fact"]==other[i]["fact"] for i,v in rows.items()),"unstable initial responses")
            current = scorer.evaluate(data,rows,saved)
            current.update(reverseChanged=[],responseDigest=builder.digest({i:v["fact"] for i,v in rows.items()}))
            _check(current==report,"different initial endpoint score "+k)
            totals[k] = report["summary"]
        if k=="before":
            saved = rows
    if audit:
        names = {f"repeat-evidence/nextLiteral/{n}.json" for n in ("forward","reverse","score")}
        data2 = archive("repeat-delta",names)
        rows,other,report = (json.loads(data2["repeat-evidence/nextLiteral/"+s+".json"])
                             for s in ("forward","reverse","score"))
        _check(rows.keys()==other.keys() and all(other[i]["stable"] and
               v["fact"]==other[i]["fact"] for i,v in rows.items()),"unstable repeat responses")
        current = scorer.evaluate(data,rows,saved)
        current.update(reverseChanged=[],responseDigest=builder.digest({i:v["fact"] for i,v in rows.items()}))
        _check(current==report,"different repeated endpoint score")
        totals["wrapped"] = report["summary"]
    return saved,totals


def _observe(q, option, reverse):
    from jstring import Inspector
    from jstring.argument_sources import ArgumentSources
    from jstring.callers import Callers
    from jstring.structure import enclosing

    file = q["file"]
    view = Inspector({file:q["source"]},literal_endpoints=option)
    ev = view.evaluator
    _check(not ev.root_of(file).has_error,"parser rejected generated query")
    if q["limits"] or q.get("indexLimits"):
        view._ensure_resolver()
        index = Callers(ev,view._resolver,view._unit,
                        **{"max_"+k:v for k,v in q.get("indexLimits",{}).items()})
        lookup = ArgumentSources(index,literal_endpoints=option,
                                 **{"max_"+k:v for k,v in q["limits"].items()})

        def ask(pos):
            node = ev.exact_node(file,**pos["byteOffset"])
            return lookup.describe(file,node,view._unit(enclosing(node),q["lang"]))
    else:
        def ask(pos):
            record = view.at(file,**pos["byteOffset"],facts="argument_sources")
            _check(record["byteOffset"]==pos["byteOffset"],"changed endpoint selection")
            return record["facts"]["argument_sources"]
    if reverse:
        ask(q["alternate"])
    answer = ask(q["query"])
    raw = deepcopy(answer)
    units = list(view._unit.units.values())
    usage = dict(units=len(units),**{name:sum(name in u.__dict__ for u in units)
                 for name in ("deep_cfg","ir","reaching","data_slice")})
    answer["reasons"].append("detachment check")
    if answer["paths"]:
        answer["paths"][0]["terminal"]["site"]["byteOffset"]["start"] = -1
    return dict(fact=raw,stable=raw==ask(q["query"]),resources=usage)


def run(data, previous, option, reverse=False):
    qs = data["queries"]
    rows = {q["id"]:_observe(q, option, reverse) for q in (reversed(qs) if reverse else qs)}
    report = scorer.evaluate(data,rows,previous)
    facts = {k:v["fact"] for k,v in rows.items()}
    return dict(literal_endpoints=option,manifest=builder.digest(data),responseDigest=builder.digest(facts),
                changed=sum(v!=previous[k]["fact"] for k,v in facts.items()),rows=rows,score=report)


def legacy(option):
    """Keep the older, intentionally different truncation target verbatim."""
    from jstring import Inspector
    panel = argument_sources.cases()
    totals,results = Counter(),{}
    for q in panel:
        view = Inspector(q["files"],literal_endpoints=option)
        mark = q["query"]
        answer = view.at(mark["file"],**mark["byteOffset"],facts="argument_sources")
        fact = answer["facts"]["argument_sources"]
        score = argument_sources.score(q,fact)
        results[q["id"]] = dict(score=score,fact=fact)
        totals.update(score)
    return dict(literal_endpoints=option,digest=argument_sources.digest(panel),totals=dict(totals),rows=results)
