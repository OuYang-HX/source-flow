"""Semantics-preserving rewrites of the frozen two-input drawing lessons."""
from collections import Counter
from pathlib import Path
import re
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring import Inspector, Request
from . import atlas, gouache_probe as base, gouache_grading as grading
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE/"results"/"local_flags"
STYLES = ("copy","merge")
CODES = dict(exact="E",wrong="W",unknown="U",refused="R",overclaimed="O")
OPTIONS = dict(locals="boolean")


def prefix(lang, style):
    py = lang=="python"
    eol = "\n" if py or lang=="go" else ";\n"

    def declare(name, expr, mutable=False):
        start = {"java":"boolean ","cpp":"bool ","c":"_Bool ","go":"","python":"",
                 "rust":"let mut " if mutable else "let "}.get(lang,"let ")
        hint = ": boolean" if lang in {"typescript","tsx","arkts"} else ""
        op = " := " if lang=="go" else " = "
        return "    "+start+name+hint+op+expr+eol

    first = "x"
    body = ""
    if style=="merge":
        # (x xor y) xor y == x, with the first xor written as an if.
        body += declare("t","x",True)
        if py:
            body += "    if y:\n        t = not t\n"
        else:
            test = "y" if lang in {"go","rust"} else "(y)"
            body += "    if "+test+" {\n        t = !t"+eol+"    }\n"
        first = "t !== y" if lang in {"javascript","typescript","tsx","arkts"} else "t != y"
    else:
        _check(style=="copy","unregistered transformation")
    return body+declare("u",first)+declare("v","y")


def change(c, style):
    line, fn, body = c["source"].split("\n",2)
    prologue = prefix(c["language"],style)
    delta = len(prologue.encode())
    source = line+"\n"+fn+"\n"+prologue+re.sub(r"\b[xy]\b",lambda m: "u" if m[0]=="x" else "v",body)
    _check(len(source.encode())==len(c["source"].encode())+delta,"changed offsets")
    events = [dict(e,start=e["start"]+delta,end=e["end"]+delta) for e in c["contract"]["events"]]
    return dict(c,source=source,start=c["start"]+delta,end=c["end"]+delta,
                contract=dict(c["contract"],events=events,comparison="condition"))


def boards():
    cases = base.boards()
    return {style:[change(c,style) for c in cases] for style in STYLES}


def register(groups):
    return dict(study=digest(Path(__file__)),grading=digest(Path(grading.__file__)),
                observe=digest(Path(base.__file__)),prior=base.REGISTERED,boards=atlas._hash(groups),options=OPTIONS)


def assess(c, item):
    obs = base._observe(c,item,"after")
    expected = grading._expected(c) if c["rows"] is not None else None
    result = grading._assess(True,obs,expected,c["rows"])
    return CODES[result["outcome"]]+str(int(result["review"]))


def collect(enabled):
    groups = boards()
    packet = dict(engine=engine_digest(),registration=register(groups),locals=enabled,answers={},timesNs={})
    for style,cases in groups.items():
        points = base._points(cases)
        codes = []
        elapsed = 0
        for c in cases:
            _check(base.previous._hit(c,points),"missing selected decision")
            contract = dict(c["contract"],**(OPTIONS if enabled else {}))
            request = Request(c["file"],c["start"],c["end"],base.FACT,contract)
            start = perf_counter_ns()
            item = Inspector({c["file"]:c["source"]}).decide(request).to_dict()
            elapsed += perf_counter_ns()-start
            codes.append(assess(c,item))
        packet["answers"][style] = "".join(codes)
        packet["timesNs"][style] = elapsed
    return packet


def summarize(cases, codes):
    _check(len(codes)==2*len(cases),"missing observation")
    result = Counter()
    for c, code, review in zip(cases,codes[::2],codes[1::2],strict=True):
        label = "regular" if c["rows"] is not None else "protection"
        valid = "EWU" if label=="regular" else "RO"
        _check(code in valid and review in "01" and (code not in "UR" or review=="1"),"invalid score")
        result[code] += 1
        result["retained"] += int(review)
        if label=="regular":
            positive = grading._expected(c)["status"] in {"none","mixed"}
            result[("T" if positive==bool(int(review)) else "F")+("P" if review=="1" else "N")] += 1
    return result


def observations(folder=ROOT):
    groups = boards()
    registration = register(groups)
    reports = {}
    for host in ("linux","windows"):
        for phase in ("before","after"):
            data = read(folder/(host+"-"+phase+".json"))
            _check(data["registration"]==registration and data["locals"]==(phase=="after")
                   and set(data["answers"])==set(groups),"different protocol")
            _check(reports.setdefault(phase,data["answers"])==data["answers"],"platform disagreement")
    return {phase:{style:summarize(groups[style],codes) for style,codes in items.items()}
            for phase,items in reports.items()}


if __name__=="__main__":
    print(observations())
