"""Rebuild bounded contract measurements without executing any example."""
from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from . import (alias_events as tickets, byte_order, finite_positions,
               contract_exercises, decision_ports, drawing_schedules, input_exercises,
               interleavings as lanes, order_exercises, predicate_table,
               predicate_transfer as transfer, semantic_exercises, sql_predicate, ticket_exercises)
from .replay import _check, _json, _write
from .structural import _save, _sha

ROOT = Path(__file__).resolve().parent
FROZEN = ROOT/"results"/"finite"
INPUT_LOCK = "834c837d6686a61ce32053090a17a48ae359d278ce8b35b172a0bc5e93cd06d3"
GROUPS = {"semantic":semantic_exercises, "contract":contract_exercises,
          "decisions":decision_ports, "inputs":input_exercises, "order":order_exercises,
          "ticket-rights":ticket_exercises}


def submission():
    files = ("input_exercises","input_cases","classroom_positions","predicate_table","byte_order")
    original = gzip.decompress((FROZEN/"input_exercises.py.gz").read_bytes())
    current = (ROOT/"input_exercises.py").read_bytes()
    _check(original.replace(b"classroom_positions as positions",b"finite_positions as positions")==current,
           "changed finite grader after separating the SQL selector")
    protocol = {name:_sha((ROOT/(name+".py")).read_bytes()) for name in files}
    protocol.update(input_exercises=_sha(original),classroom_positions=_sha((ROOT/"finite_positions.py").read_bytes()))
    record = dict(input_exercises.manifest(),protocol=protocol)
    _check(_sha(_json(record))==INPUT_LOCK,"changed selection or labels")
    return record


def _stable(name, run, times):
    both = []
    times[name] = []
    for reverse in (False,True):
        start = perf_counter_ns()
        answer = run(reverse)
        times[name].append(perf_counter_ns()-start)
        both.append(answer)
    _check(_json(both[0])==_json(both[1]),"unstable query order "+name)
    return both[0]


def _remove(row,*keys):
    return {k:v for k,v in row.items() if k not in keys}


def _probes(engine):
    # Only the outer clock and the direction flag are omitted. A cold and
    # a warm pass must still agree on every query, including budget guards.
    for name,module in (("tables",predicate_table),("digits",byte_order)):
        data = module.register()
        for mode in ("typed","public"):
            yield name+"-"+mode,lambda rev,m=module,d=data,k=mode:m.replay(d,k,rev),"counts"
    sql = sql_predicate.inventory()["rows"]
    for mode in ("module","public"):
        yield "sql-"+mode,lambda rev,k=mode:_remove(sql_predicate.run(sql,k,rev),
              "reverse","coldNs","repeatNs","engine"),"counts"
    for group in ("portable","sql"):
        yield "transfer-"+group,lambda rev,g=group:_remove(transfer.run(g,engine,rev),
              "reverse","ns","coldNs","siblingNs","repeatNs","engine"),"scores"
    for mode in ("event_protocol","guarded_events","typed","public"):
        yield "tickets-"+mode,lambda rev,k=mode:tickets.run(k,reverse=rev),"totals"
    yield "lanes",lambda rev:_remove(lanes.measure(reverse=rev),"engine","reverse","timesMs"),"grades"
    data = drawing_schedules.register()
    yield "schedules",lambda rev:drawing_schedules.run(data,rev),"summary"


def measure(out,times,engine):
    panels = {}
    for name,run,metric in _probes(engine):
        record = _stable(name,run,times)
        counts = record[metric]
        if metric=="scores":
            _check(not record["changes"],"unstable domain transfer")
            counts = counts["counts"]
        if metric=="totals":
            _check(not record["unstable"],"unstable ticket query")
        _save(out,name,record)
        panels[name] = counts
    return panels


def _selector(module,questions):
    if module is order_exercises:
        return module.collect()
    return module.collect(module.population(questions))


def project(name, data):
    module = GROUPS[name]
    _check(data["manifest"]==json.loads(_json(module.manifest())),"changed questions "+name)
    cells,report = module.tally(data["answers"],data["hits"])
    _check(_json(cells)==_json(data["cells"]) and _json(report)==_json(data["report"]),
           "changed external assessment "+name)
    return cells,report


def classroom(name,times):
    module = GROUPS[name]
    qs,_ = module.freeze()
    registration = module.manifest()
    start = perf_counter_ns()
    hits = _selector(module,qs)
    times[name+"-transport"] = perf_counter_ns()-start
    answers = _stable(name,lambda reverse:module.observe(qs,reverse=reverse),times)
    cells,report = module.tally(answers,hits)
    return dict(manifest=registration,hits=hits,answers=answers,cells=cells,report=report)


def build(out):
    """Keep deterministic observations and timings in separate files."""
    out.mkdir(parents=True)
    times,engine = {},engine_digest()
    _write(out,"input-lock",submission())
    panels = measure(out,times,engine)
    (out/"inputs.yml").write_bytes(finite_positions.render(input_exercises.SELECTORS))
    for name in GROUPS:
        data = _save(out,name,classroom(name,times))
        cells,report = project(name,data)
        panels[name] = dict(grades=report["grades"],cells=len(cells),
                            transport=report["transport"]["totals"])
        if name=="ticket-rights":
            panels[name]["supplemental"] = report["supplemental"]
    _check(engine==engine_digest(),"changed contract engine")
    result = dict(schema=1,engineSha256=engine,panels=panels,
                  evidence={p.name:_sha(p.read_bytes()) for p in sorted(out.iterdir())})
    _write(out,"summary",result)
    _write(out,"measurements",times)
    return result


def records():
    """Decode the archived JSON bytes without extracting any local path from the manifest."""
    registration = json.loads((FROZEN/"verification29.json").read_bytes())
    hashes = json.loads((FROZEN/"summary.json").read_bytes())["evidence"]
    content = gzip.decompress((FROZEN/"observations.json.gz").read_bytes())
    cursor, result = 0, {}
    for key,(length,digest) in sorted(registration["records"].items()):
        data = content[cursor:cursor+length]
        _check(0 < length == len(data) and _sha(data)==digest==hashes[key],
               "damaged archived observation "+key)
        result[key.removesuffix(".json")] = json.loads(data)
        cursor += length
    _check(cursor==len(content) and set(hashes)-set(registration["records"])=={"inputs.yml","input-lock.json"},
           "incomplete archived observations")
    return result


def historical():
    """Keep a distinct first attempt even when an opt-in contract subsequently helps."""
    rows = {}
    for name in ("history","ticket-history"):
        content = json.loads(gzip.decompress((FROZEN/(name+".json.gz")).read_bytes()))
        _check(not rows.keys() & content.keys(),"repeated initial attempt")
        rows.update(content)
    for key,trial in rows.items():
        digest = trial["hashes"]
        registered = {"first":trial["answers"],"reverse":trial["answers"],"hits":trial["hits"]}
        saved = trial["saved"]
        if key=="inputs":
            registered["grade"] = saved
        else:
            _check(not any(saved["stability"].values()),"unstable original answers "+key)
            registered.update(manifest=saved["manifest"],report=saved,
                              stability=saved["stability"],timings=trial["timing"])
        _check({n+".json":_sha(_json(r)) for n,r in registered.items()}==digest,
               "different historical responses "+key)
    return rows


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",required=True,type=Path)
    print(_json(build(**vars(parser.parse_args()))["panels"]).decode().strip())
