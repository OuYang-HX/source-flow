"""Offline readback and scoring with the Python standard library only."""
from __future__ import annotations
from collections import Counter, defaultdict
from functools import lru_cache
import json
from pathlib import Path
from statistics import median
import sys

from register import SRC, ARMS, ROUNDS, SIZES, encoded, expected, schedule, sets, setup, sha


def check(condition, msg):
    if not condition:
        raise ValueError(msg)


def nstats(values):
    data=sorted(values)
    return {"n":len(data),"median":median(data),"p95":data[(95*len(data)-1)//100]}


def norm(r):
    def span(q):
        return dict(bytes=[q["byteOffset"][p] for p in ("start","end")],
            start=[q["start"]["line"],q["start"]["column"]],
            end=[q["end"]["line"],q["end"]["column"]])
    w=r["metaVariables"]["single"]["WIDTH"]
    return dict(file=r["file"].replace("\\","/").removeprefix("./"),
        language=r["language"],ruleId=r["ruleId"],text=r["text"],width=w["text"],
        at=span(r["range"]),capture=span(w["range"]))


def multi(values):
    return Counter(encoded(v) for v in values)


def compare(actual,expected):
    a,b=multi(actual),multi(expected)
    return {"missing":(b-a).total(),"extra":(a-b).total(),"correct":(a&b).total()}


def score(root):
    if not __debug__:
        raise ValueError("no optimized mode")
    m=setup()
    check((SRC/"manifest.json").read_bytes()==encoded(m),"changed manifest")
    check((SRC/"schedule.json").read_bytes()==encoded(schedule()),"changed schedule")
    runtime=json.loads((root/"runtime.json").read_bytes())
    check(runtime["manifest"]==sha(encoded(m)) and runtime["plan"]==m["plans"]
          and runtime["rule"]==m["rule"], "different workload")
    check(runtime["minimumAbi"] <= runtime["grammarAbi"] <= runtime["maximumAbi"],"ABI")
    inputs=sets()
    truth=expected(inputs)
    gold={g:[r["key"] for r in rows] for g,rows in truth.items()}
    timing=[json.loads(v) for v in (root/"times.jsonl").read_bytes().splitlines()]
    locked=[(r["round"],r["group"],r["direction"],arm) for r in schedule() for arm in r["arms"]]
    check([(r["round"],r["group"],r["direction"],r["arm"]) for r in timing]==locked,
        "changed, incomplete or reordered run")
    keys=defaultdict(set)
    details=defaultdict(set)
    originals=defaultdict(set)
    scores={}
    errors=[]
    times=defaultdict(lambda:defaultdict(dict))
    counts=Counter()

    @lru_cache(maxsize=64)
    def blob(h,ext):
        check(len(h)==64 and set(h)<=set("0123456789abcdef"),"bad digest")
        data=(root/"records"/(h+"."+ext)).read_bytes()
        check(sha(data)==h,"altered "+ext)
        return data

    @lru_cache(maxsize=64)
    def answer(h,g,has_detail):
        full=json.loads(blob(h,"json"))
        normalized=[r["key"] for r in full]
        for k in normalized:
            for loc,field in (("at","text"),("capture","width")):
                a,b=k[loc]["bytes"]
                check(inputs[g][k["file"]][a:b]==k[field].encode(),"wrong byte slice")
        check(all(("detail" in r)==has_detail for r in full),"lost structural status")
        wire=json.dumps(normalized,ensure_ascii=False,separators=(",",":")).encode()
        result={"keys":compare(normalized,gold[g])}
        if has_detail:
            result["details"]=compare(full,truth[g])
        return sha(wire),result,normalized

    @lru_cache(maxsize=64)
    def raw(h):
        data=blob(h,"ndjson")
        rows=sorted((norm(json.loads(v)) for v in data.splitlines()),
            key=lambda k:(k["file"],k["at"]["bytes"]))
        return len(data),rows

    for row in timing:
        g,i,arm=row["group"],row["round"],row["arm"]
        h=row["rows"]
        k,s,normalized=answer(h,g,arm!="match")
        check(row["keys"]==k and row["matches"]==len(normalized),"normalized digest")
        check(row["initialNativeParses"]==(0 if arm=="cli" else m["groups"][g]["files"]),"parse total")
        target=(m["groups"][g]["files"] if arm=="double-all" else
                len({x["file"] for x in normalized}) if arm in ("cli","double-hit") else 0)
        check(row["freshParses"]==target,"reparse total")
        keys[g].add(k)
        if arm!="match":
            details[g].add(h)
        scores.setdefault(g,{})[h]=s
        if any(d["missing"] or d["extra"] for d in s.values()):
            errors.append([g,i,arm,h])
        if arm=="cli":
            size,want=raw(row["cliNDJSON"])
            check(size==row["cliBytes"] and want==normalized,"NDJSON projection")
            originals[g].add(row["cliNDJSON"])
            check(row["replayNs"]>0,"missing CLI tail")
        else:
            check(all(row[f] is None for f in ("cliNDJSON","cliBytes","replayNs")),"extra CLI payload")
        check(row["elapsedNs"]>0,"nonpositive time")
        counts["warmup" if i<0 else "measured"]+=1
        if i>=0:
            bucket=times[g][i]
            bucket[arm]=row["elapsedNs"]
            if arm=="cli":
                bucket["cli+reparse"]=row["elapsedNs"]+row["replayNs"]
                bucket["cli-tail"]=row["replayNs"]

    table={}
    for n in map(str,SIZES):
        pairs=times[n]
        check(len(pairs)==ROUNDS,"round count")
        for b in pairs.values():
            b["hit-minus-single"]=b["double-hit"]-b["single"]
            b["all-minus-single"]=b["double-all"]-b["single"]
            b["single-minus-match"]=b["single"]-b["match"]
        table[n]={}
        for d,r in [("both",[0,1]),("forward",[0]),("reverse",[1])]:
            group=[b for i,b in pairs.items() if i%2 in r]
            table[n][d]={k:nstats([a[k] for a in group]) for k in group[0]}
            table[n][d]["singleFasterThanHit"]=sum(a["hit-minus-single"]>0 for a in group)
    stability={g:dict(keys=len(keys[g]),fullAnswers=len(details[g]),
                        rawStreams=len(originals[g])) for g in truth}
    success=not errors and all(len(keys[g])==len(details[g])==1 for g in truth)
    return dict(ok=success, samples=dict(counts),workloads=m["groups"],errors=errors,
                scores=scores,stability=stability,runtime=runtime,elapsedNs=table)


if __name__=="__main__":
    summary=score(Path(sys.argv[1]))
    print(json.dumps(summary,indent=2,sort_keys=True))
    if not summary["ok"]:
        sys.exit(2)
