"""Hand-marked, text-only SQL structure probes. No database or SQL execution."""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
from time import perf_counter_ns


_MARKS = re.compile(r"«([^:]+):|»")
_FIELDS = ("relations", "joins", "nested")


def _bytes(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def _digest(value):
    return sha256(_bytes(value)).hexdigest()


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _rel(value):
    return "«object_reference:" + value + "»"


def _sub(inner):
    return "«select:(" + inner + ")»"


def _derived(inner, alias):
    return "«subquery:" + _sub(inner) + " AS " + alias + "»"


def _join(text, form="inner", condition="on", natural=False):
    return f"«{form}-{condition}-{int(natural)}:{text}»"


def _read(marked, group, guard=None, offset=0):
    stack, raw, selected, end = [], bytearray(), None, 0
    out = {k:[] for k in _FIELDS}
    for match in _MARKS.finditer(marked):
        raw.extend(marked[end:match.start()].encode())
        if match[1]:
            stack.append((match[1],len(raw),raw.count(b"\n")+1))
        else:
            label, left, line = stack.pop()
            loc = dict(line=line, byteOffset=dict(start=left,end=len(raw)))
            if label == "pick":
                _require(selected is None, "multiple selections")
                selected = loc
            elif label == "select":
                out["nested"].append(dict(**loc,kind=label))
            elif label in {"object_reference", "subquery"}:
                out["relations"].append(dict(**loc,kind=label))
            else:
                kind, condition, natural = label.split("-")
                out["joins"].append(dict(**loc,kind=kind,condition=None if condition=="None" else condition,
                                         natural=bool(int(natural))))
        end = match.end()
    raw.extend(marked[end:].encode())
    _require(not stack and selected and "«" not in raw.decode() and "»" not in raw.decode(),"invalid annotation")
    selected["byteOffset"]["start"] += offset
    for items in out.values():
        items.sort(key=lambda a:a["byteOffset"]["start"])
    q = dict(file="Gallery.sql",source=raw.decode(),selection=selected)
    key = _digest(q)
    summary = None if guard else dict(**selected,**out,counts={k:len(out[k]) for k in _FIELDS})
    return dict(id=key,**q),dict(id=key,group=group,guard=guard,expected=summary)


def _scenes():
    def outer(tag, sql, guard=None, *, prefix="-- 纸张 · 色阶\n", suffix=";\n", offset=0):
        return _read(prefix+"«pick:"+sql+"»"+suffix,tag,guard,offset)

    yield outer("projection","SELECT 7")
    yield outer("projection","SELECT 2",prefix="",suffix="")
    yield outer("projection","SELECT 'FROM InnerName JOIN Other' AS caption, 4 /* SELECT hidden */",
                guard="location", suffix="\n")
    yield outer("projection","SELECT 'FROM InnerName JOIN Other' AS caption, /* SELECT hidden */ 4")
    yield outer("projection","SELECT "+_sub("SELECT 8")+" AS edge, 2")
    yield outer("projection","SELECT COALESCE("+_sub("SELECT 8")+", "+_sub("SELECT 7")+")")
    yield outer("projection","SELECT CASE WHEN "+_sub("SELECT 1")+" > 0 THEN "+_sub("SELECT 9")+" ELSE 3 END")
    yield outer("projection","SELECT "+_sub("SELECT (SELECT 8 FROM Ink) FROM Mix")+" FROM "+_rel("Canvas"))
    yield outer("projection","SELECT "+_sub("SELECT 1")+", "+_sub("SELECT 1")+", "+_sub("SELECT 1"))
    yield outer("relations","SELECT * FROM "+_rel("Plane"))
    yield outer("relations","SELECT DISTINCT p.x FROM "+_rel("studio.Panel AS p"))
    yield outer("relations",'SELECT "层".* FROM '+_rel('"颜色" AS "层"'))
    yield outer("relations","SELECT p.x, b.y FROM "+_rel("Pages p")+", "+_rel("Pages b")+", "+_rel("Notes"))
    yield outer("relations","SELECT p.w FROM "+_derived("SELECT w FROM Cards","p"))
    yield outer("relations","SELECT p.w FROM "+_derived(
        "SELECT w FROM Cards c JOIN Legend l ON c.id=l.id WHERE c.h IN (SELECT h FROM Part)","p"))
    yield outer("relations","SELECT * FROM "+_derived("SELECT 1 AS i","p")+", "+_derived("SELECT 2 AS j","q"))
    yield outer("relations","SELECT x FROM "+_rel("Layer"),prefix="SELECT 1;\n-- 画线\n",suffix="; SELECT 2;")
    yield outer("relations","SELECT * FROM "+_rel("Board"),prefix="SELECT * FROM Board; ")
    yield outer("relations","SELECT * FROM "+_rel("Board"),suffix=";\nSELECT * FROM Board;")
    for op,kind in (("JOIN","inner"),("INNER JOIN","inner"),("LEFT JOIN","left"),
                    ("LEFT OUTER JOIN","left"),("RIGHT JOIN","right"),("FULL OUTER JOIN","full")):
        item = _join(op+" "+_rel("Layers AS l")+" ON b.id = l.id", kind)
        yield outer("joins","SELECT b.id FROM "+_rel("Boards b")+"\n"+item)
    yield outer("joins","SELECT * FROM "+_rel("Pads")+" "+_join("CROSS JOIN "+_rel("Sizes"),"cross",None))
    yield outer("joins","SELECT * FROM "+_rel("Frames")+" "+_join("NATURAL JOIN "+_rel("Edges"),"inner",None,True))
    yield outer("joins","SELECT * FROM "+_rel("Frames")+" "+_join(
        "NATURAL LEFT OUTER JOIN "+_rel("Edges"),"left",None,True))
    yield outer("joins","SELECT b.width FROM "+_rel("Frames b")+"\n"+_join(
        "JOIN "+_rel("Bounds c")+" USING (id, tint)",condition="using"))
    yield outer("joins","SELECT * FROM "+_rel("Pages p")+" "+_join(
        "LEFT /* JOIN paper */ JOIN "+_rel("Labels l")+" ON p.x=l.x","left"))
    yield outer("joins","SELECT * FROM "+_rel("Pages p")+" "+_join("JOIN "+_derived(
        "SELECT x FROM Edge e JOIN Brush b ON e.x=b.x","f")+" ON p.x=f.x")+" "+_join(
        "CROSS JOIN "+_rel("Inks"),"cross",None))
    yield outer("joins","SELECT p.id FROM "+_rel("Pages p")+" "+_join(
        "JOIN "+_rel("Notes n")+" ON n.width > "+_sub("SELECT max(w) FROM Widths")))
    yield outer("predicate","SELECT x FROM "+_rel("Pads")+" WHERE EXISTS "+_sub("SELECT 1 FROM Templates"))
    yield outer("predicate","SELECT x FROM "+_rel("Pads")+" WHERE x NOT IN "+_sub(
        "SELECT h FROM Box WHERE id IN (SELECT ix FROM Dots)"))
    yield outer("predicate","SELECT x FROM "+_rel("Pads")+" WHERE x IN ("+_sub("SELECT 2")+", "+_sub("SELECT 8")+")")
    yield outer("predicate","SELECT x FROM "+_rel("Pads")+" WHERE x > ANY"+_sub("SELECT h FROM Tags"))
    yield outer("clauses","SELECT count(*) FROM "+_rel("Pens")+" GROUP BY hue HAVING count(*)>"+_sub("SELECT 0")+
                " ORDER BY "+_sub("SELECT 1")+" LIMIT 3 OFFSET 1")
    yield outer("clauses","SELECT sum(h) OVER (PARTITION BY x ORDER BY y) FROM "+_rel("Cards")+
                " WHERE width IN "+_sub("SELECT w FROM Dimensions")+" ORDER BY y")
    yield outer("clauses","sElEcT /* hidden */ "+_sub("SELECT 2 FROM Base")+" AS a FROM "+
                _derived("SELECT x FROM Nodes","n")+"\n"+_join("JOIN "+_derived("SELECT x FROM Rect","r")+
                " ON r.x="+_sub("SELECT 4"))+" WHERE EXISTS "+_sub("SELECT 1 FROM Dots"))
    # Registered capacities are combined across the three reported lists.
    for n in (1,8,31,32,48,96,128,129):
        sql="SELECT "+", ".join(_sub("SELECT "+str(i)) for i in range(n))
        yield outer("sibling-blocks",sql,"entries" if n>128 else None)
    for n in (8,32,64,127,128):
        clause=" AND ".join(f"x{i} IN "+_sub(f"SELECT k FROM Band{i}") for i in range(n))
        # A balanced tree avoids making the number of leaves a depth test.
        terms=clause.split(" AND ")
        while len(terms)>1:
            terms=["("+terms[k]+" AND "+terms[k+1]+")" if k+1<len(terms) else terms[k]
                   for k in range(0,len(terms),2)]
        yield outer("predicate-blocks","SELECT * FROM "+_rel("Bands")+" WHERE "+terms[0],
                    "entries" if n>=128 else None)
    for n in (1, 5, 32, 63, 64):
        items=["SELECT "+_sub("SELECT 4")+" FROM "+_rel("Patch AS a")]
        for i in range(n):
            items.append(_join(f"JOIN "+_rel(f"Ink{i} i{i}")+f" ON a.x=i{i}.x"))
        yield outer("mixed-output","\n".join(items),"entries" if 2+2*n>128 else None)
    for n in (127,128,129):
        yield outer("relation-count","SELECT * FROM "+", ".join(_rel("D"+str(i)) for i in range(n)),
                    "entries" if n>128 else None)
    for n in (2,128,256,1200,1600):
        body="SELECT "+", ".join(map(str,range(n)))
        yield outer("pruned-body","SELECT d.* FROM "+_derived(body,"d"))
        yield outer("outer-work",body+" FROM "+_rel("Sketch"),"work" if n==1600 else None)
    # A plain list of n numeric terms has 3*n+2 child edges under the
    # statement. Each inserted comment is one extra direct child.
    for comments in (2,3):
        terms=", ".join(map(str,range(1364)))
        yield outer("work-boundary","SELECT "+("/* chip */ "*comments)+terms,"work" if comments==3 else None)
    for n in (12,48,60,61,72):
        deep="("*n+"5"+")"*n
        yield outer("pruned-depth","SELECT "+_sub("SELECT "+deep)+" FROM "+_rel("Page"))
        yield outer("outer-depth","SELECT "+deep+" FROM "+_rel("Page"),"depth" if n>60 else None)
    body="SELECT z AS w FROM Corners"
    for _ in range(40):
        body="SELECT w FROM ("+body+") f"
    yield outer("pruned-depth","SELECT d.w FROM "+_derived(body,"d"))
    # Wrong scopes include valid AST nodes, inexact spans and complete program selections.
    for sample in ("«pick:SELECT n» FROM Squares;", "SELECT «pick:n» FROM Squares;",
                   "SELECT n FROM «pick:Squares»;", "SELECT «pick:(SELECT 2 FROM Lines)» AS width;",
                   "SELECT («pick:SELECT x FROM Lines») AS width;", "«pick:SELECT 1; SELECT 2;»",
                   "«pick:SELECT * FROM Squares;»", "SELECT 1; «pick:SELECT» n FROM Squares;",
                   "WITH p AS («pick:SELECT 1») SELECT * FROM p;"):
        yield _read(sample,"selection","location")
    yield outer("selection","SELECT * FROM Sheets","location",offset=1)
    for sql in ("WITH q AS (SELECT 1) SELECT * FROM q",
                "SELECT id FROM A UNION SELECT id FROM B",
                "SELECT * FROM (SELECT n FROM A UNION SELECT n FROM B) AS d",
                "SELECT n FROM Paper p JOIN LATERAL (SELECT x FROM Grid) g ON TRUE",
                "SELECT x FROM band(2) AS b",
                "SELECT * FROM (Square s JOIN Bounds b ON b.x=s.x) AS t"):
        yield outer("scope",sql,"unsupported")
    for sql in ("SELECT 1 FROM", "SELECT x FROM Pads WHERE x IN (SELECT y FROM )",
                "SELECT (SELECT 1 FROM ) AS x", "SELECT x FROM A JOIN B ON"):
        yield outer("malformed",sql,"parse")
    yield outer("malformed","SELECT x FROM Boards","parse",suffix="; SELECT 2 FROM ;")


def freeze():
    questions, labels = zip(*_scenes(), strict=True)
    _require(len(questions)==len({q["id"] for q in questions}),"duplicate request")
    return list(questions), list(labels)


FROZEN = dict(queries="3ef9b8cba2b367910d0247107c2fc76b8790bc3fbd7c5c18a9d4155cc8ff5447",
              labels="584dc0dee0e8c7a5ed6dfb0781e6d58cb8737af827dff743feef2ab6965a7bab",
              count=104)
BASELINE = "e3f7811c3df3cdec898f8e017bcc47e1f61492c418844fa2b193233a0e1f532a"


def manifest():
    q,y=freeze()
    summary=dict(queries=_digest(q),labels=_digest(y),count=len(q))
    _require(summary==FROZEN,"changed SQL registration")
    return summary


def _loc(item):
    return dict(line=item.get("line"),byteOffset=item.get("byteOffset"))


def _summary(clause):
    # The baseline also reports columns and recursively reports inner blocks.
    # Compare only the positions and kinds common to both facts.
    out=_loc(clause)
    for key in _FIELDS:
        out[key]=[]
        for entry in clause[key]:
            info=dict(**_loc(entry),kind=entry["kind"])
            if key=="joins":
                info.update(natural=entry["natural"],condition=entry["condition"])
            out[key].append(info)
    out["counts"]={key:len(out[key]) for key in _FIELDS}
    return out


def _inspect(view, file, span, mode):
    from jstring.inspection import FACTS
    lo,hi=span["start"],span["end"]
    if mode in FACTS:
        return view.at(file,lo,hi,facts=mode)
    _require(mode=="query_outline","missing registered syntax")
    # Until public dispatch is installed, call just the independent fact.
    from jstring.query_outline import describe
    from jstring.structure import enclosing, position
    node=view.evaluator.exact_node(file,lo,hi)
    unit=view._unit(enclosing(node),view.evaluator.language_of(file)) if node else None
    result=describe(None,file,node,unit)
    return dict(file=file,**(position(node) if node else {}),facts={mode:result})


def _judge(mode, q, y, reply):
    fact=reply["facts"][mode]
    known=y["expected"] is not None
    if mode=="syntax" and not known:
        return "other-baseline-complete" if fact["complete"] else "other-baseline-incomplete"
    _require(type(fact["complete"]) is bool and type(fact["reasons"]) is list
             and bool(fact["reasons"])!=fact["complete"],"inconsistent completeness")
    if not fact["complete"]:
        if mode=="query_outline":
            _require(not any(fact.get(k) for k in _FIELDS) and fact.get("counts") is None,
                     "partial outer facts on unknown")
        return "missed" if known else "guarded"
    if not known:
        return "overclaim"
    _require(reply["file"]==q["file"] and _bytes(_loc(reply))==_bytes(q["selection"]),"position")
    if mode=="syntax":
        data=fact["query"]
        _require(data["complete"] is True and len(data["statements"])==1,"legacy shape")
        stmt=data["statements"][0]
        _require(stmt["kind"]=="select","legacy statement kind")
    else:
        _require(fact["kind"]=="query-outline" and fact["scope"]=="outer-select","fact kind")
        stmt=fact
    actual=_summary(stmt)
    if mode=="query_outline":
        _require(_bytes(actual["counts"])==_bytes(fact["counts"]),"incorrect totals")
        _require(sum(actual["counts"].values())<=128,"output cap")
        for key in _FIELDS:
            _require(_bytes(actual[key])==_bytes(fact[key]),"extra text or nested payload")
    for field in actual:
        _require(_bytes(actual[field])==_bytes(y["expected"][field]),"different "+field)
    return "exact"


def score(mode, answers):
    questions, labels=freeze()
    counts, groups, details=Counter(), {}, {}
    for q,y in zip(questions,labels,strict=True):
        reply=answers.get(q["id"])
        reason=None
        try:
            status=_judge(mode,q,y,reply)
        except (ValueError, TypeError, AttributeError, KeyError, IndexError) as exc:
            status="wrong"
            reason=str(exc) if type(exc) is ValueError else type(exc).__name__
        counts[status]+=1
        groups.setdefault(y["group"],Counter())[status]+=1
        details[q["id"]]=dict(group=y["group"],status=status,reason=reason,guard=y["guard"])
    return dict(counts=dict(counts),groups=groups,details=details)


def pressure_inputs():
    # These two archived exercises are separate from the new registration.
    # Never call their comparison policy with a partial nested summary.
    from .semantic_cases import _queries
    rows=[]
    for q,y in _queries():
        if y["stress"]:
            rows.append(dict(id=q["id"],file=q["file"],source=q["source"],
                             selection=q["requests"][0]["site"],labels={k:y[k] for k in ("table","joins","nested")}))
    _require(len(rows)==2,"changed historical comparison")
    return rows


def pressure_score(mode, answers):
    result={}
    for q in pressure_inputs():
        reply=answers[q["id"]]
        fact=reply.get("facts",{}).get(mode)
        if not fact or not fact.get("complete"):
            result[q["id"]]="unresolved" if fact else "query-error"
            continue
        label=q["labels"]
        node=fact["query"]["statements"][0] if mode=="syntax" else fact
        ok=(_loc(node)==q["selection"] and node["relations"] and node["relations"][0]["kind"]=="object_reference"
            and _loc(node["relations"][0])==label["table"]
            and [_loc(t) for t in node["joins"]]==label["joins"]
            and [_loc(t) for t in node["nested"]]==label["nested"]
            and all(t["kind"]=="select" for t in node["nested"]))
        if mode=="query_outline":
            ok=ok and node["counts"]=={k:len(node[k]) for k in _FIELDS}
        result[q["id"]]="outer-match" if ok else "different"
    return result


def _stats(numbers):
    v=sorted(numbers)
    n=len(v)
    return dict(n=n,p50=v[(n-1)//2],p95=v[(95*n-1)//100],total=sum(v)) if n else dict(n=0)


def observe(rows, mode, reverse=False):
    from jstring import Inspector
    answers, changed, costs={}, {}, {}
    for q in rows[::-1] if reverse else rows:
        key=q["id"]
        start=perf_counter_ns()
        view=Inspector({q["file"]:q["source"]})
        setup=perf_counter_ns()-start

        def ask():
            try:
                return _inspect(view,q["file"],q["selection"]["byteOffset"],mode)
            except Exception as exc:
                return dict(error=type(exc).__name__)

        start=perf_counter_ns()
        first=ask()
        query=perf_counter_ns()-start
        answers[key]=json.loads(_bytes(first))
        start=perf_counter_ns()
        again=ask()
        repeat=perf_counter_ns()-start
        costs[key]=dict(setup=setup,query=query,repeat=repeat)
        if _bytes(answers[key])!=_bytes(first) or _bytes(first)!=_bytes(again):
            changed[key]=again
    return dict(answers=answers,digest=_digest(answers),changes=changed,ns=costs,
                summaryNs={k:_stats(row[k] for row in costs.values()) for k in ("setup","query","repeat")})


def measure(mode, engine, reverse=False):
    from evaluation.cwe.replay import engine_digest
    from jstring.inspection import FACTS
    _require(engine_digest()==engine,"different engine")
    data=dict(manifest=manifest(), mode=mode, engine=engine, reverse=reverse,
              entry="public" if mode in FACTS else "standalone")
    if mode=="query_outline":
        from jstring import query_outline as module
        data["module"]=sha256(Path(module.__file__).read_bytes()).hexdigest()
    data.update(observe(freeze()[0],mode,reverse))
    data["scores"]=score(mode,data["answers"])
    data["extra"]=observe(pressure_inputs(),mode,reverse)
    data["extra"]["scores"]=pressure_score(mode,data["extra"]["answers"])
    _require(engine_digest()==engine,"engine changed during collection")
    return data


def rescore(path):
    raw=Path(path).read_bytes()
    data=json.loads(gzip.decompress(raw) if raw.startswith(b"\x1f\x8b") else raw)
    _require(data["manifest"]==manifest(),"unexpected frozen panel")
    for batch,judge in ((data,score),(data["extra"],pressure_score)):
        _require(batch["digest"]==_digest(batch["answers"]),"different responses")
        _require(_bytes(batch["scores"])==_bytes(judge(data["mode"],batch["answers"])),"score mismatch")
        for key in ("setup","query","repeat"):
            _require(_stats(r[key] for r in batch["ns"].values())==batch["summaryNs"][key],"time mismatch")
    return data


def main():
    command=argparse.ArgumentParser(description=__doc__)
    command.add_argument("--mode",choices=["syntax","query_outline"])
    command.add_argument("--engine")
    command.add_argument("--out",type=Path)
    command.add_argument("--reverse",action="store_true")
    command.add_argument("--rescore",type=Path)
    args=command.parse_args()
    if args.rescore:
        data=rescore(args.rescore)
    elif args.mode and args.out and args.engine:
        data=measure(args.mode,args.engine,args.reverse)
        with args.out.open("xb") as out:
            out.write(_bytes(data))
    elif not (args.mode or args.engine or args.out or args.reverse):
        print(json.dumps(manifest(),sort_keys=True))
        return
    else:
        command.error("measurement requires --mode, --engine and --out")
    print(json.dumps(dict(mode=data["mode"],reverse=data["reverse"],digest=data["digest"],
                          counts=data["scores"]["counts"],changes=len(data["changes"]),ns=data["summaryNs"],
                          extra=Counter(data["extra"]["scores"].values())),sort_keys=True))


if __name__=="__main__":
    main()
