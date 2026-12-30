"""Replay the two registered integer projection cohorts. No compiler or fixture execution."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from evaluation.cwe.replay import engine_digest, protocol
from . import bounds_oracle as previous, equivalent, replay_compare, restriction_oracle as oracle
from .replay import _check, _json, _write
from .structural import _save

LOCK = "7e2184c2e64ceba36a6c8838cd0850488dee9663b34eeee54cd59fd2c4f32f1d"
ROOT = Path(__file__).resolve().parent


def _sha(raw):
    return sha256(raw).hexdigest()


def _load(path):
    return json.loads(path.read_bytes())


def registration():
    raw = (ROOT/"relations_lock.json").read_bytes()
    _check(_sha(raw)==LOCK, "changed relation inventory")
    lock = json.loads(raw)
    frozen = lock["frozen"]
    _check(_sha(_json(frozen))==lock["registration"] and frozen["base"]==oracle.BASELINE
           and frozen["protocol"]==protocol(), "inconsistent relation freeze")
    for name,key in (("restriction_oracle.py","oracle"),("restriction_oracle.md","protocolText")):
        actual = (ROOT/name).read_text(encoding="utf-8").encode()
        _check(_sha(actual)==frozen[key], "changed oracle "+name)
    return lock


def match(lock, group, arm, packet, result):
    expected = lock["first"][group][arm]
    _check(packet["digest"]==expected["observations"] and
           _sha((json.dumps(result,sort_keys=True,indent=2)+"\n").encode())==expected["score"],
           "changed initial projection or grade")


def run(out, reference=None):
    lock = registration()
    engine = engine_digest()
    out.mkdir(parents=True)
    times, panels = {}, {}
    reference = reference or ROOT/"results"/"relations"/"reference"
    for cohort in oracle.LOCKS:
        q,y = oracle.freeze(cohort)
        prior = _load(reference/(cohort+".json"))
        baseline = oracle._score(q,y,prior)
        _check(baseline==_load(reference/(cohort+"-score.json")), "inconsistent comparison")
        match(lock,cohort,"old",prior,baseline)

        packets = [oracle._measure(q,engine,reverse=reverse) for reverse in (False,True)]
        times[cohort] = [{k:packet.pop(k) for k in ("coldNs","repeatNs")} for packet in packets]
        both = [oracle._score(q,y,p,prior) for p in packets]
        _check(packets[0]["answers"]==packets[1]["answers"] and both[0]==both[1],
               "order dependent projections")
        packet = _save(out,cohort,packets[0])
        result = _save(out,cohort+"-score",both[0])
        if engine==lock["frozen"]["engine"]:
            match(lock,cohort,"candidate",packet,result)
        panels[cohort] = {k:v for k,v in result.items() if k not in {"engine","rows","groups"}}
    _check(engine_digest()==engine, "changed engine package")
    summary = dict(schema=1,engineSha256=engine,lock=LOCK,panels=panels,
                   evidence={p.name:_sha(p.read_bytes()) for p in out.iterdir()})
    _write(out,"summary",summary)
    _write(out,"measurements",times)
    return summary


def changed_bounds(before, after):
    """Adjudicate the earlier cohort without normalizing away any answer change."""
    first, left = equivalent._read(before)
    last, right = equivalent._read(after)
    _check(first==oracle.BASELINE and left.keys()==right.keys(),"different numeric population")
    changes, headers = {}, {}
    for name in sorted(left):
        if left[name]==right[name]:
            continue
        a, fields = replay_compare._normalize(before,name,first)
        b, new = replay_compare._normalize(after,name,last)
        _check(fields==new,"incompatible engine fields")
        if a==b:
            headers[name] = fields
            continue
        _check(name in {"bounds-blind.json","bounds-blind-score.json"},"unexpected changed ledger "+name)
        changes[name] = dict(before=left[name],after=right[name])
    data = previous.inventory("blind")
    packets = [_load(d/"bounds-blind.json") for d in (before,after)]
    grades = [previous.score(data,p) for p in packets]
    for folder,report in zip((before,after), grades,strict=True):
        _check(report==_load(folder/"bounds-blind-score.json"),"different bound grades")
    x,y = [p["answers"] for p in packets]
    _check(x.keys()==y.keys()=={r["id"] for r in data["rows"]},"different bounds selections")
    transitions, changed = Counter(), []
    for a,b in zip(*(s["rows"] for s in grades),strict=True):
        key = a["id"]
        _check(key==b["id"],"misaligned selection")
        kind = a["grade"]+" -> "+b["grade"]
        transitions[kind] += 1
        if x[key]!=y[key]:
            changed.append(dict(id=key,transition=kind,before=x[key],after=y[key]))
    return dict(before=first,after=last,unchanged=len(left)-len(changes),headers=headers,changes=changes,
                transitions=transitions,selections=changed)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("out",type=Path)
    cli.add_argument("--reference",type=Path)
    args = cli.parse_args()
    print(_json(run(args.out,args.reference)).decode().strip())
