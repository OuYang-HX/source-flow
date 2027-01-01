"""Move every declared action behind one or two ordinary Boolean helper calls."""
from collections import Counter
from pathlib import Path
import re
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring.review import review
from jstring.review_queue import select
from . import atlas, event_requirement_study as base
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE/"results"/"event_helpers"
STYLES = ("forward", "nested")
OPTIONS = dict(helpers="direct")


def change(c, nested):
    lang,src = c["language"],c["source"]
    py = lang=="python"
    head = base.gouache_cases._HEADERS[lang][1]
    outer,_,body = src.partition(head)
    eol = "" if py or lang=="go" else ";"
    negate = "not " if py else "!"
    extra = []

    def helper(name, params, steps):
        decl = head.replace("draw(",name+"(")
        old = head[head.index("(")+1:head.index(")")].split(", ")
        formals = ", ".join(old[:params]) or ("void" if lang=="c" else "")
        decl = decl[:decl.index("(")+1] + formals + decl[decl.index(")"):]
        if lang=="java":
            decl = "static "+decl
        extra.append(decl+"\n"+"\n".join("    "+line for line in steps)+("\n" if py else "\n}\n"))

    for i,(action,table) in enumerate(sorted(c["options"]["events"].items())):
        one = isinstance(table[0],list)
        send,relay = "sendTone"+str(i),"relayTone"+str(i)
        def forward(match):
            arg = match[1]
            _check(bool(arg)==one,"different action shape")
            values = ([arg] if one else [])+(["y"] if nested else [])
            return (relay if nested else send)+"("+", ".join(values)+")"

        body,count = re.subn(r"\b"+action+r"\(([^()]*|randomTone\(\))\)",forward,body)
        if not count:
            continue
        helper(send,int(one),[action+"("+((negate if nested else "")+"x" if one else "")+")"+eol])
        if nested:
            call = send+"("+(negate+"x" if one else "")+")"+eol
            test = "y" if one else "x"
            if py:
                steps = ["if "+test+":", "    "+call, "    return", call]
            else:
                if lang not in {"rust","go"}:
                    test = "("+test+")"
                steps = ["if "+test+" {","    "+call,"    return"+eol,"}",call]
            helper(relay,1+int(one),steps)
    rewritten = outer+"".join(extra)+head+body
    pos = rewritten.encode().rindex(b"show()")
    return dict(c,source=rewritten,start=pos,end=pos+6)


def groups():
    _check(base.register()==read(base.ROOT/"checks.json")["registration"],"changed original tasks")
    return {style:[change(c,style=="nested") for c in base.tasks().values()] for style in STYLES}


def register(data):
    return dict(script=digest(Path(__file__)),prior=digest(base.ROOT/"checks.json"),
                inputs=atlas._hash(data),options=OPTIONS)


def _grade(c,f,depth):
    if c["group"]=="protection":
        return "G" if f["comparison"]=="unknown" and not f["complete"] else "!"
    if f["comparison"]=="unknown":
        return "U"
    if not (f["complete"] and f["comparison"]==c["expected"] and base.witness(c,f)):
        return "W"
    raw = c["source"].encode()
    for item in f["events"]:
        parent = item.get("frame",-1)
        for prefix in (("sendTone","relayTone") if depth==2 else ("sendTone",)):
            if not 0<=parent<len(f.get("frames",[])):
                return "W"
            frame = f["frames"][parent]
            call,decl = [p["byteOffset"] for p in (frame["site"],frame["declaration"])]
            name = raw[call["start"]:call["end"]].split(b"(",1)[0]
            if not name.startswith(prefix.encode()) or name+b"(" not in raw[decl["start"]:decl["end"]]:
                return "W"
            parent = frame["parent"]
        if parent!=-1:
            return "W"
    return "E"


def collect(enabled):
    data = groups()
    saved = dict(engine=engine_digest(),registration=register(data),helpers=enabled,answers={},timesNs={})
    for depth,(style,cases) in enumerate(data.items(),1):
        codes,elapsed = [],0
        for c in cases:
            a,b,file = c["start"],c["end"],c["file"]
            raw = c["source"].encode()
            _check(raw[a:b]==b"show()","changed observation")
            record = dict(file=file,text="show()",ruleId=base.calls.label(c),
                          range=dict(byteOffset=dict(start=a,end=b)))
            options = dict(c["options"],**(OPTIONS if enabled else {}))
            start = perf_counter_ns()
            report = review(None,{file:raw},[record],whole_match=True,facts=c["fact"],contract=options)
            kept,_ = select(report,base.QUEUE)
            elapsed += perf_counter_ns()-start
            f = report["items"][0]["after"]["facts"][c["fact"]]
            codes.append(_grade(c,f,depth)+str(int(bool(kept))))
        saved["answers"][style] = "".join(codes)
        saved["timesNs"][style] = elapsed
    return saved


def summarize(cases, codes):
    _check(len(codes)==2*len(cases),"incomplete answers")
    out = Counter()
    for c,code,bit in zip(cases,codes[::2],codes[1::2],strict=True):
        sent = bit=="1"
        out[code] += 1
        out["kept"] += int(sent)
        if c["group"]=="regular":
            out[("T" if sent==(c["expected"]=="present") else "F")+("P" if sent else "N")] += 1
        elif not sent:
            out["lostGuard"] += 1
    return out


def observations(folder=ROOT):
    data = groups()
    spec = register(data)
    out = {}
    for host in ("linux","windows"):
        for phase in ("before","after"):
            x = read(folder/(host+"-"+phase+".json"))
            _check(x["registration"]==spec and x["helpers"]==(phase=="after")
                   and set(x["answers"])==set(data),"different tasks")
            _check(out.setdefault(phase,x["answers"])==x["answers"],"platform disagreement")
    return {phase:{style:summarize(data[style],codes) for style,codes in entries.items()}
            for phase,entries in out.items()}


if __name__=="__main__":
    print(observations())
