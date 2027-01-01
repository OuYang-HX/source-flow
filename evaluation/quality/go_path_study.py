"""Lift every named data table in the pinned Go path tests into inert Go source."""
from collections import Counter
import json
from hashlib import sha256
from pathlib import Path
import re
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring import Inspector, Request
from . import album_reference
from .atlas import _hash
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE/"results"/"go_path"
SIZE = dict(Clean=36, Split=5, Join=11, Ext=5, Base=11, Dir=13, IsAbs=8)
FACT = "text_acceptance"
CONTROL = "control-fern"


def rows(path):
    raw = Path(path).read_bytes()
    _check(sha256(raw).hexdigest()==album_reference.HASH,"expected unchanged Go table")
    names = {k.lower()+"tests":k for k in SIZE}
    items = []
    for name, body in re.findall(r"var (\w+) = \[\]\w+\{(.*?)\n}",raw.decode(),re.S):
        key = names[name.lower()]
        for entry in map(str.strip,body.splitlines()):
            if not entry or entry.startswith("//"):
                continue
            _check(entry.startswith("{") and entry.endswith("},"),"unexpected data row")
            content = entry[1:-2].replace("[]string{","[").replace("}","]")
            arg, *labels = json.loads("["+content+"]")
            _check(len(labels)==(2 if key=="Split" else 1),"unexpected result arity")
            items.append((key,arg if key=="Join" else [arg],labels))
    _check(Counter(x[0] for x in items)==SIZE,"changed reference counts")
    return items


def _render(key, args, want):
    expr = "path."+key+"("+", ".join(json.dumps(s) for s in args)+")"
    label = want[0]
    if key=="Split":
        stmt = 'left, right := '+expr+'\n        label = left + "|" + right'
        label = "|".join(want)
    elif key=="IsAbs":
        stmt = 'if '+expr+' { label = "yes" } else { label = "no" }'
        label = "yes" if label else "no"
    else:
        stmt = "label = "+expr
    _check(type(label) is str and label != CONTROL, "control overlap")
    source = ('package gallery\nimport "path"\nfunc paint(day bool) {\n'
              '    label := "'+CONTROL+'"\n    if day {\n        '+stmt+'\n    }\n    draw(label)\n}\n')
    return source.encode(),label


def _one(key, args, want, guard):
    data, expected = _render(key,args,want)
    if guard:
        data = data.replace(b'import "path"',b'import path "gallery/shapes"')
    def accept(word):
        return dict(kind="allow", case="exact",words=[word])
    contract = dict(actual=accept(expected),expected=accept(CONTROL),relation="different",transforms="literal")
    pos = data.rindex(b"label)")
    request = Request("Sheet.go",pos,pos+5,FACT,contract)
    start = perf_counter_ns()
    r = Inspector({"Sheet.go":data}).decide(request)
    elapsed = perf_counter_ns()-start
    _check(r.reason.value in {"solved","unsupported","exhausted"}, "unexpected failure")
    f = r.answer["facts"][FACT]
    if f["complete"]:
        answer = "exact" if (f["inputs"]==2 and f["actualRows"]==[1] and f["expectedRows"]==[0]
                             and f["disputed"]==[0,1] and not f["excluded"]) else "wrong"
    else:
        answer = "unknown"
    return answer,_hash(r.to_dict()),elapsed


def run(path):
    data = rows(path)
    scores = []
    time = Counter()
    for i,(key,args,want) in enumerate(data):
        row = dict(method=key,index=i)
        for label, flag in (("public",False),("guard",True)):
            state, proof, cost = _one(key,args,want,flag)
            row[label] = [state,proof]
            time[label] += cost
        scores.append(row)
    return dict(script=digest(Path(__file__)),upstream=album_reference.HASH,
                inputs=_hash(data),engine=engine_digest(),answers=scores,timesNs=time)


def summarize(packet):
    _check(packet["script"] == digest(Path(__file__)) and packet["upstream"] == album_reference.HASH,
           "different table or scoring")
    records = packet["answers"]
    _check(Counter(x["method"] for x in records) == SIZE and
           [r["index"] for r in records] == list(range(sum(SIZE.values()))), "lost inputs")
    outcomes = {key:Counter() for key in SIZE}
    for row in records:
        item = outcomes[row["method"]]
        item[row["public"][0]] += 1
        item["guardFailures"] += int(row["guard"][0]!="unknown")
    return outcomes


def observations(root=ROOT):
    result = {}
    previous = None
    for rev in ("before","after"):
        a,b = (read(root/f"{os}-{rev}.json") for os in ("linux","windows"))
        _check(dict(a,timesNs=b["timesNs"])==b,"cross-platform drift")
        if previous:
            _check(previous["engine"]!=a["engine"] and previous["inputs"]==a["inputs"], "different comparison")
        result[rev] = summarize(a)
        previous = a
    return result


if __name__=="__main__":
    print(observations())
