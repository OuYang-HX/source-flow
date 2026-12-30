"""Independent predicate tables and witness validation, using no language runtime."""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
import gzip
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from time import perf_counter_ns


DIGEST = {
    "portable":"21745602d5250e1bcdf934f6b389c1a870dbcfb4d6ab1deb89e8115096a525dd",
    "sql":"b799fc7cbdb82f1a459c8b507125e8f676dfebaa973732ae57fcfd2a35af54a2",
}


def encode(data):
    return json.dumps(data,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()


def digest(data):
    return sha256(encode(data)).hexdigest()


def _engine(root):
    value=sha256()
    for path in sorted(root.rglob("*.py"),key=lambda p:p.relative_to(root).as_posix()):
        name=path.relative_to(root).as_posix()
        checksum=sha256(path.read_text(encoding="utf-8").encode()).hexdigest()
        value.update(json.dumps([name,checksum],separators=(",",":")).encode()+b"\n")
    return value.hexdigest()


def panel(group):
    path=Path(__file__).with_name("predicate_transfer_"+group+".json")
    raw=path.read_bytes()
    if sha256(raw).hexdigest()!=DIGEST[group]:
        raise ValueError("changed panel bytes")
    rows=json.loads(raw)
    if digest(rows)!=DIGEST[group] or len({r["id"] for r in rows})!=len(rows):
        raise ValueError("changed canonical panel")
    return rows


def _key(scene):
    return "sql_predicate" if scene["lang"]=="sql" else "predicate_table"


def _labels(sql):
    return ("true","false","unknown") if sql else ("true","false")


def _points(ctx,sql):
    if ctx["policy"]!="exact":
        raise ValueError("no numerical domain on a protected item")
    prompt=ctx["contract"]
    axes=[v["values"] for v in prompt["columns"]] if sql else [
        range(a,b+1) for a,b in prompt["intervals"]]
    return list(product(*axes))


def _position(node,goal,file):
    return (type(node) is dict and node.get("file",file)==file and node.get("line")==goal["line"]
            and type(node.get("line")) is int and encode(node.get("byteOffset"))==encode(goal["byteOffset"]))


def _evidence(received,wanted,file,sql):
    if type(received) is not list or len(received)!=len(wanted):
        return False
    loc="reference" if sql else "declaration"
    values="values" if sql else "interval"
    for actual,expected in zip(received,wanted):
        if (type(actual) is not dict or type(actual.get("index")) is not int
                or actual["index"]!=expected["index"] or actual.get("sort")!=expected["sort"]
                or encode(actual.get(values))!=encode(expected[values])
                or not _position(actual.get(loc),expected[loc],file)):
            return False
    return True


def _bits(answer,labels,n):
    strings=[answer.get(s+"Bits") for s in labels]
    if any(type(b) is not str or len(b)!=n or set(b)-{"0","1"} for b in strings):
        return None
    return [[s for s,b in zip(labels,strings) if b[i]=="1"] for i in range(n)]


def grade(scene,ctx,answer):
    sql=scene["lang"]=="sql"
    axes="columns" if sql else "parameters"
    names=_labels(sql)
    goal,policy=ctx["expected"],ctx["policy"]
    n=goal["inputs"] if goal is not None else 0
    stats=Counter(queries=1,points=n,unobservedPoints=n)
    stats[policy]+=1
    issues=set()
    first=None
    def finish(label):
        stats[label]+=1
        return dict(outcome=label,issues=sorted(issues),counts=dict(stats),firstMismatch=first)
    if type(answer) is not dict:
        return finish("missing")
    if "error" in answer:
        if policy=="invalid-request" and answer.get("validator") is True:
            return finish("requestRejected")
        return finish("queryError")
    aligned=(answer.get("file")==scene["file"] and
             _position(answer,scene["selection"],scene["file"]))
    if not aligned:
        issues.add("unaligned")
    facts=answer.get("facts")
    fact=facts.get(_key(scene)) if type(facts) is dict else None
    if type(fact) is not dict:
        return finish("missing")
    complete,why=fact.get("complete"),fact.get("reasons")
    if (fact.get("kind")!=("sql-predicate" if sql else "predicate-table")
            or type(complete) is not bool or type(why) is not list or bool(why)==complete
            or any(type(s) is not str or not s for s in why)):
        issues.add("shape")
    if complete is not True:
        if fact.get("status")!="unknown" or fact.get("verdict")!="unknown":
            issues.add("unknown-status")
        fields=["inputs","counts"]+[name+suffix for name in names for suffix in ("Witness","Bits")]
        if sql:
            fields.append("passed")
        if fact.get(axes)!=[] or any(fact.get(s) is not None for s in fields):
            issues.add("residual")
        if issues:
            return finish("invalidUnknown")
        return finish("withheld" if goal is None else "unresolved")
    if goal is None:
        return finish("overclaim")
    if fact.get("status")!="exact":
        issues.add("exact-status")
    if not _evidence(fact.get(axes),goal[axes],scene["file"],sql):
        issues.add("axis-evidence")
    for field in ("inputs","counts","verdict")+(("passed",) if sql else ()):
        if field not in fact or encode(fact[field])!=encode(goal[field]):
            issues.add(field)
    for label in names:
        witness=label+"Witness"
        if witness not in fact or encode(fact[witness])!=encode(goal[witness]):
            issues.add(witness)
    wanted=_bits(goal,names,n)
    observed=_bits(fact,names,n)
    if observed is None:
        issues.add("bits-shape")
    elif aligned:
        stats["unobservedPoints"]=0
        for i,(expected,found) in enumerate(zip(wanted,observed,strict=True)):
            if found==expected:
                stats["correctPoints"]+=1
            else:
                stats["incorrectPoints"]+=1
                issues.add("wrong-bit")
                if len(found)!=1:
                    issues.add("not-one-hot")
                if first is None:
                    first=dict(index=i,point=list(_points(ctx,sql)[i]),expected=expected[0],reported=found)
    return finish("different" if issues else "strict")


def score(rows,answers):
    totals=Counter()
    by_lang,details={},{}
    for scene in rows:
        group=by_lang.setdefault(scene["lang"],Counter())
        for ctx in scene["contexts"]:
            result=grade(scene,ctx,answers.get(ctx["id"]))
            for counts in (totals,group):
                counts.update(result["counts"])
                counts.update("issue-"+s for s in result["issues"])
            details[ctx["id"]]=dict(result,family=scene["family"],lang=scene["lang"])
    return dict(counts=dict(totals),languages={k:dict(v) for k,v in by_lang.items()},details=details)


def _stats(values):
    t=sorted(values)
    n=len(t)
    return dict(n=n,total=sum(t),p50=t[(n-1)//2],p95=t[(95*n-1)//100]) if n else dict(n=0)


def run(group,engine,reverse=False):
    import jstring
    root=Path(jstring.__file__).parent
    if _engine(root)!=engine:
        raise ValueError("unregistered engine")
    rows=panel(group)
    answers,changes,clock={},{},{}
    for scene in reversed(rows) if reverse else rows:
        start=perf_counter_ns()
        try:
            view=jstring.Inspector({scene["file"]:scene["source"]})
        except Exception as exc:
            for ctx in scene["contexts"]:
                answers[ctx["id"]]=dict(error=type(exc).__name__,validator=False)
            continue
        setup=perf_counter_ns()-start
        order=list(reversed(scene["contexts"])) if reverse else scene["contexts"]
        original={}
        def ask(request):
            try:
                return view.assess(scene["file"],**scene["selection"]["byteOffset"],
                                   fact=_key(scene),contract=request)
            except Exception as exc:
                return dict(error=type(exc).__name__,validator=isinstance(exc,ValueError))
        for i,ctx in enumerate(order):
            ident=ctx["id"]
            request=deepcopy(ctx["contract"])
            start=perf_counter_ns()
            initial=ask(request)
            elapsed=perf_counter_ns()-start+(setup if i==0 else 0)
            original[ident]=initial
            answers[ident]=json.loads(encode(initial))
            if encode(request)!=encode(ctx["contract"]):
                changes.setdefault(ident,{})["mutatedContract"]=request
            request=deepcopy(ctx["contract"])
            start=perf_counter_ns()
            repeat=ask(request)
            warm=perf_counter_ns()-start
            clock[ident]=dict(firstNs=elapsed,warmNs=warm,newView=i==0)
            if encode(repeat)!=encode(answers[ident]):
                changes.setdefault(ident,{})["repeat"]=repeat
        for ctx in reversed(order):
            ident=ctx["id"]
            after=ask(deepcopy(ctx["contract"]))
            if encode(after)!=encode(answers[ident]):
                changes.setdefault(ident,{})["afterOtherBoxes"]=after
            if encode(original[ident])!=encode(answers[ident]):
                changes.setdefault(ident,{})["changedFirst"]=original[ident]
    if digest(rows)!=DIGEST[group] or _engine(root)!=engine:
        raise ValueError("panel or engine changed")
    return dict(group=group,engine=engine,manifest=DIGEST[group],reverse=reverse,answers=answers,
                answerDigest=digest(answers),changes=changes,scores=score(rows,answers),ns=clock,
                coldNs=_stats(v["firstNs"] for v in clock.values() if v["newView"]),
                siblingNs=_stats(v["firstNs"] for v in clock.values() if not v["newView"]),
                repeatNs=_stats(v["warmNs"] for v in clock.values()))


def rescore(file):
    b=Path(file).read_bytes()
    raw=json.loads(gzip.decompress(b) if b.startswith(b"\x1f\x8b") else b)
    group=raw["group"]
    if digest(raw["answers"])!=raw["answerDigest"] or raw["manifest"]!=DIGEST[group]:
        raise ValueError("measurement changed")
    if digest(raw["scores"])!=digest(score(panel(group),raw["answers"])):
        raise ValueError("score changed")
    return raw


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--panel",choices=sorted(DIGEST))
    p.add_argument("--engine")
    p.add_argument("--out",type=Path)
    p.add_argument("--rescore",type=Path)
    p.add_argument("--reverse",action="store_true")
    args=p.parse_args()
    if args.rescore:
        result=rescore(args.rescore)
    elif args.engine and args.panel and args.out:
        result=run(args.panel,args.engine,args.reverse)
        with args.out.open("xb") as stream:
            stream.write(encode(result))
    elif not args.engine and not args.out:
        for k in ([args.panel] if args.panel else DIGEST):
            rows=panel(k)
            print(k,len(rows),sum(len(row["contexts"]) for row in rows),DIGEST[k])
        return
    else:
        p.error("measurement requires panel, engine and output")
    print(json.dumps(dict(group=result["group"],digest=result["answerDigest"],
                          changed=len(result["changes"]),counts=result["scores"]["counts"],
                          coldNs=result["coldNs"],siblingNs=result["siblingNs"],repeatNs=result["repeatNs"]),
                     sort_keys=True))


if __name__=="__main__":
    main()
