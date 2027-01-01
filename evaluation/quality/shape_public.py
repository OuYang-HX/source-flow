"""Replay all top-level draft 2020-12 assertions as preselected source literals."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns
from zipfile import ZipFile

from evaluation.cwe.replay import engine_digest
from jstring.review import review
from jstring.review_queue import select
from .replay import _check, _json
from .scaling import digest

TAG = "245a45abc90190c0bff04d97e6d2b541b4bb9f12"
CONTENT = "9ea572f517f4395ecb04eb92e464ab03698664866e0941c42fe248abf4e2b29d"
LICENSE = "837402bd25fad9b704265801ca3f92566a98157c1f9a7acd6f446299ba1c305a"
COUNT = 1300
VALID = 763


def read_archive(path):
    base = "JSON-Schema-Test-Suite-"+TAG+"/"
    prefix = base+"tests/draft2020-12/"
    with ZipFile(path) as z:
        names = [p for p in z.namelist() if p.startswith(prefix) and p.endswith(".json")
                 and "/" not in p[len(prefix):]]
        _check(len(names)==len(set(names))==46 and all(z.getinfo(p).file_size <= 1<<20
               for p in [*names,base+"LICENSE"]), "different test set")
        _check(sha256(z.read(base+"LICENSE")).hexdigest()==LICENSE, "different license")
        raw = {p[len(prefix):-5]:z.read(p) for p in sorted(names)}
    h = sha256()
    for k,data in sorted(raw.items()):
        h.update(k.encode()+b"\0"+sha256(data).digest())
    _check(h.hexdigest()==CONTENT, "different tests")
    return {k:json.loads(v) for k,v in raw.items()}


def literal(x, ext):
    if type(x) is list:
        return "["+",".join(literal(v,ext) for v in x)+"]"
    if type(x) is dict:
        return "{"+",".join(literal(k,ext)+":"+literal(v,ext) for k,v in x.items())+"}"
    if ext=="py" and (x is None or type(x) is bool):
        return repr(x)
    return json.dumps(x, allow_nan=False, ensure_ascii=False)


def options(x):
    if type(x) is dict:
        return {k:options(v) for k,v in x.items()}
    if type(x) is list:
        return [options(v) for v in x]
    if type(x) is float:
        if not x.is_integer():
            raise ArithmeticError
        x = int(x)
    if type(x) is int and abs(x)>=2**53:
        raise ArithmeticError
    return x


def vote(schema,data,ext):
    try:
        contract = dict(index=0, schema=options(schema))
    except ArithmeticError:
        return "E","1"  # No CLI encoding in the common integer-only contract format.
    path = "Page."+ext
    text = "draw("+literal(data,ext)+")"
    src = text.encode()
    hit = dict(file=path,ruleId="call-"+ext,text=text,range=dict(byteOffset=dict(start=0,end=len(src))))
    result = review(None,{path:src},[hit],whole_match=True,facts="value_schema",contract=contract)
    side = result["items"][0]["after"]
    f = side["facts"]["value_schema"]
    sent = bool(select(result,"value-schema")[0])
    if not f["complete"]:
        _check(f["reasons"] and f["status"] in ("unsupported","exhausted"),"unexpected incomplete result")
        return "U",str(int(sent))
    _check(f["site"]["byteOffset"]==hit["range"]["byteOffset"] and f["index"]==0
           and f["argument"]["byteOffset"]==dict(start=5,end=len(src)-1)
           and f["comparison"]==("absent" if f["valid"] else "present"),"wrong argument or verdict")
    return ("A" if f["valid"] else "P"),str(int(sent))


def score(report,ext):
    totals = Counter()
    for family,rows in report["families"].items():
        c = Counter()
        for truth,vote,sent in zip(rows["valid"],rows[ext]["votes"],rows[ext]["sent"],strict=True):
            _check(truth in "01" and sent in "01" and vote in "APUE","bad record")
            valid,kept = truth=="1",sent=="1"
            unknown = vote in "UE"
            c.update(dict(inputs=1,valid=int(valid),unsupportedInput=int(vote=="E"),
                          unknownValid=int(unknown and valid),unknownInvalid=int(unknown and not valid),
                          droppedUnknown=int(unknown and not kept),kept=int(kept),
                          fp=int(valid and kept),fn=int(not valid and not kept)))
            c["unknown" if unknown else "exact" if (vote=="A")==valid else "wrong"] += 1
        totals.update(c)
    _check(totals["inputs"]==COUNT and totals["valid"]==VALID and len(report["families"])==46,
           "changed denominator")
    return dict(totals)


def collect(path):
    suites = read_archive(path)
    families = {}
    times = Counter()
    for name,groups in sorted(suites.items()):
        cases = [(g["schema"],t["data"],t["valid"]) for g in groups for t in g["tests"]]
        item = families[name] = dict(valid="".join(str(int(ok)) for _,_,ok in cases))
        for ext in ("js","py"):
            start = perf_counter_ns()
            rows = [vote(s,x,ext) for s,x,_ in cases]
            times[ext] += perf_counter_ns()-start
            item[ext] = dict(votes="".join(v for v,_ in rows),sent="".join(k for _,k in rows))
    report = dict(content=CONTENT,license=LICENSE,commit=TAG,adapter=digest(Path(__file__)),
                  engine=engine_digest(),elapsedNs=dict(times),families=families)
    report["scores"] = {ext:score(report,ext) for ext in ("js","py")}
    return report


if __name__=="__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    parser.add_argument("output",type=Path)
    args = parser.parse_args()
    output = collect(args.archive)
    with args.output.open("xb") as stream:
        stream.write(_json(output))
    print(json.dumps(output["scores"]))
