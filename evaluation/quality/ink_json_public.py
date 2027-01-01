"""Compare raw UTF-8 grammar checks and the Python/JS argument transports."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring.review import review
from jstring.review_queue import select
from .replay import _check, _json
from .scaling import digest

PIN = "1ef36fa01286573e846ac449e8683f8833c5b26a"
LICENSE = "8bd0e0578be788c617ea01d18b2a8146e3746ae50bddadc65a5f9d3aad08ad49"
CONTENT = "49e2c2bf3d42389cd5391a7c828a6a9b8f8d101318ea18a09c3a2ccd642fe129"


def files(root):
    _check(digest(root/"LICENSE")==LICENSE,"different license")
    paths = sorted((root/"test_parsing").glob("*.json"))
    _check(len(paths)==318 and all(p.is_file() and not p.is_symlink() and p.stat().st_size<=250001
           for p in paths),"different sample population")
    h = sha256()
    rows = []
    for p in paths:
        data = p.read_bytes()
        h.update(p.name.encode()+b"\0"+sha256(data).digest())
        rows.append((p.name[0],data))
    _check(h.hexdigest()==CONTENT and Counter(c for c,_ in rows)==dict(y=95,n=188,i=35),"changed labels")
    return rows


def source(data,ext):
    try:
        value = data.decode("utf-8")
    except UnicodeDecodeError:
        return "E1"
    if len(data)>65536:
        return "B1"
    quoted = json.dumps(value,ensure_ascii=False)
    body = ("def page():\n    x = "+quoted+"\n    draw(x)\n" if ext=="py" else
            "function page(){ const x = "+quoted+"; draw(x); }")
    raw = body.encode()
    a = raw.rindex(b"draw(x)")
    file = "Page."+ext
    part = dict(text="x",range=dict(byteOffset=dict(start=a+5,end=a+6)))
    hit = dict(file=file,ruleId="call-"+ext,text="draw(x)",range=dict(byteOffset=dict(start=a,end=a+7)),
               metaVariables=dict(single={"X":part}))
    report = review(None,{file:raw},[hit],facts="text_structure",captures="X",contract={"model":"json-syntax"})
    kept = str(int(bool(select(report,"text-structure")[0])))
    f = report["items"][0]["after"]["facts"]["text_structure"]
    if not f["complete"]:
        _check(f["reasons"],"unexplained abstention")
        return "U"+kept
    _check(f["inputs"]==1 and not f["excluded"] and f["matching"]+f["other"]==[0]
           and [p["byteOffset"] for p in f["evidence"] if p["role"]=="selected read"]==
               [part["range"]["byteOffset"]],"incorrect selected byte range")
    return ("P" if f["matching"] else "A")+kept


def raw(data):
    from jstring.decision_errors import Exhausted, Unsupported
    from jstring.json_text import syntax_bytes
    try:
        return "P1" if syntax_bytes(data) else "A0"
    except (Unsupported,Exhausted):
        return "U1"


def score(labels,bits):
    _check(Counter(labels)==dict(y=95,n=188,i=35),"different denominator")
    out = Counter()
    for label,code,bit in zip(labels,bits[::2],bits[1::2],strict=True):
        _check(code in "PAUEB" and bit in "01","bad vote")
        kept = bit=="1"
        if label=="i":
            out["optional"+code] += 1
            continue
        positive = label=="n"
        unknown = code in "UEB"
        out["unknown" if unknown else "exact" if (code=="P")==positive else "wrong"] += 1
        out["encoding"] += code=="E"
        out["transportBudget"] += code=="B"
        out["unknownPositive"] += unknown and positive
        out["lostUnknown"] += unknown and not kept
        out["fp"] += kept and not positive
        out["fn"] += not kept and positive
    return dict(out)


def collect(root):
    rows = files(root)
    labels = "".join(t for t,_ in rows)
    result = dict(pin=PIN,content=CONTENT,license=LICENSE,labels=labels,
                  engine=engine_digest(),adapter=digest(Path(__file__)),layers={})
    for ext in ("raw","py","js"):
        start = perf_counter_ns()
        bits = "".join(raw(b) if ext=="raw" else source(b,ext) for _,b in rows)
        result["layers"][ext] = dict(elapsedNs=perf_counter_ns()-start,bits=bits,score=score(labels,bits))
    return result


if __name__=="__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("output",type=Path)
    args = parser.parse_args()
    output = collect(args.root)
    with args.output.open("xb") as stream:
        stream.write(_json(output))
    print(json.dumps({k:v["score"] for k,v in output["layers"].items()}))
