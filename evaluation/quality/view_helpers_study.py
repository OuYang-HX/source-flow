"""Lift every eligible crop operation into a local helper without changing the hand labels."""
from collections import Counter
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring.review import review
from jstring.review_queue import select
from . import atlas, view_frames_study as base
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE/"results"/"view_helpers"


def transform(case, nested):
    lang,src = case["language"],case["source"]
    header = base.helper_local_cases._header
    mark = header(lang,"paint","flag side",False)
    prefix,_,body = src.partition(mark)
    if "crop(" not in body:
        return None
    blank = "    " if lang=="java" else ""
    suffix = "" if lang in ("go","python") else ";"
    def helper(name, *steps):
        lines = [header(lang,name,"piece",True)]
        lines.extend(blank+"    "+step+suffix for step in steps)
        if lang!="python":
            lines.append(blank+"}")
        return "\n".join(lines)+"\n\n"+blank
    extra = helper("framePart", "return crop(piece)")
    if nested:
        declaration = {"java":"int ","c":"int ","cpp":"int ","go":"","python":"","rust":"let "}.get(lang,"let ")
        assign = " := " if lang=="go" else " = "
        extra += helper("frameTwice", declaration+"inner"+assign+"framePart(piece)", "return crop(inner)")
    text = prefix+extra+mark+body.replace("crop(","frameTwice(" if nested else "framePart(")
    delta = len(text.encode())-len(src.encode())
    return dict(case, source=text, start=case["start"]+delta, end=case["end"]+delta)


def _traces(f, nested):
    for p in f["paths"]:
        created = set()
        for event in p["events"]:
            if event["role"]!="derive":
                continue
            depth = len(event["sites"])
            if depth not in ((2,3) if nested else (2,)):
                return False
            if depth==2 and nested and event["parent"] not in created:
                return False
            created.add(event["handle"])
        if nested and len(created)%2:
            return False
    return True


def collect():
    rows = base.tasks()
    _check(base.register(rows)==read(base.ROOT/"checks.json")["registration"],"changed source cards")
    counts,times,proof,inputs = {},Counter(),[],[]
    for group,nested in (("one",False),("nested",True)):
        counts[group] = {k:Counter() for k in ("calibration","heldout")}
        for key,original in rows.items():
            c = transform(original,nested)
            if c is None:
                continue
            inputs.append([group,key,atlas._hash(c)])
            a,b = c["start"],c["end"]
            raw = c["source"].encode()
            _check(raw[a:b] in (b"retire(x)",b"color(x)"),"changed target")
            hit = dict(file=c["file"],ruleId=base.calls.label(c),text=raw[a:b].decode(),
                       range=dict(byteOffset=dict(start=a,end=b)))
            start = perf_counter_ns()
            rep = review(None,{c["file"]:raw},[hit],facts=c["fact"],contract=c["options"],whole_match=True)
            selected = bool(select(rep,base.QUEUE)[0])
            times[group] += perf_counter_ns()-start
            f = rep["items"][0]["after"]["facts"][c["fact"]]
            _check(f["status"] in ("solved","unsupported","exhausted"),"unexpected failure")
            proof.append([group,key,atlas._hash(rep),selected])
            counter = counts[group][c["split"]]
            counter.update(inputs=1, selected=int(selected))
            if c["expected"]=="unknown":
                counter.update(guards=1, guardFailures=int(f["complete"] or not selected))
            else:
                counter.update(regular=1)
                counter[("t" if selected==(c["expected"]=="present") else "f")+("p" if selected else "n")] += 1
                if not f["complete"]:
                    counter["unknown"] += 1
                elif f["comparison"]==c["expected"] and base._witness(c,f) and _traces(f,nested):
                    counter["exact"] += 1
                else:
                    counter["wrong"] += 1
    return dict(script=digest(Path(__file__)), source=digest(base.ROOT/"checks.json"), engine=engine_digest(),
                inputs=atlas._hash(inputs), answers=dict(proof=atlas._hash(proof), counts=counts), timesNs=times)


def observations(folder=ROOT):
    result = {}
    for phase in ("before","after"):
        first,second = (read(folder/f"{os}-{phase}.json") for os in ("linux","windows"))
        _check(first["script"]==digest(Path(__file__)) and first["source"]==digest(base.ROOT/"checks.json")
               and first==dict(second,timesNs=first["timesNs"]),"cross-platform or script drift")
        if phase=="before":
            old = first
        else:
            _check(first["inputs"]==old["inputs"] and first["engine"]!=old["engine"],"changed comparison")
        result[phase] = {k:sum(map(Counter,v.values()),Counter()) for k,v in first["answers"]["counts"].items()}
    return result


if __name__=="__main__":
    print(observations())
