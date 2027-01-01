"""Move an unchanged ribbon to fresh mutable storage before drawing it."""
from . import open_words_study as base
from .paired_sites import Pair
from .replay import _json, _check
from .scaling import HERE, read

ROOT = HERE/"results"/"stored_words"
LANGS = {"python","javascript","typescript","tsx","arkts","java","go"}


def transform(c):
    lang,held = c["language"],c["split"]=="heldout"
    java,py,go = lang=="java",lang=="python",lang=="go"
    typed = lang in ("typescript","tsx","arkts")
    text = "String " if java else "" if py or go else "let "
    typ = ": string[]" if typed else ""
    declare = "StringBuilder " if java else "" if py else "let "
    make = "new StringBuilder()" if java else "[]"
    method = "WriteString" if go else "append" if java or py else "push"
    eol = "" if py or go else ";"
    src,a,b = base._render(lang,False,("x",))
    steps = ["var pad strings.Builder" if go else declare+"pad"+typ+" = "+make]
    if held and not go:
        steps.append(declare+"saved"+typ+" = pad")
    for i,part in enumerate(c["pieces"]):
        value = part if part in ("x","y") else {"?":"missing(x)","!":"shade(y)"}.get(part,'"'+part+'"')
        target = "saved" if held and not go and i%2 else "pad"
        steps.append(target+"."+method+"("+value+")")
    if held and not go:
        steps.extend(["pad = "+make,'pad.'+method+'("~")'])
    ref = "saved" if held and not go else "pad"
    selected = ('"".join('+ref+")" if py else "pad.String()" if go else
                ref+(".toString()" if java else '.join("")'))
    if held:
        steps.extend([text+"image"+(" := " if go else " = ")+selected,ref+"."+method+'("~")'])
        selected = "image"
    call = "draw("+selected+")"
    steps.append(call)
    src = src[:a]+(eol+"\n    ").join(steps)+src[b:]
    if go:
        src = src.replace("package sketch\n",'package sketch\nimport "strings"\n')
    start = src.encode().rindex(call.encode())
    return dict(c,source=src,start=start,end=start+len(call.encode()))


def groups():
    _check(base.register()==read(base.ROOT/"checks.json")["registration"],"changed prior study")
    cases = [transform(c) for c in base.tasks().values() if c["language"] in LANGS]
    _check(len(cases)==len({(c["language"],c["source"]) for c in cases})==336,"duplicate storage positions")
    return {s:[c for c in cases if c["split"]==s] for s in ("calibration","heldout")}


def witness(c,f):
    join, = [row for row in f["nodes"] if row["kind"]=="text-join"]
    steps = [e["action"] for e in join["storageEvents"]]
    held = c["split"]=="heldout"
    return (len(join.get("edges",[]))==len(c["pieces"]) and f["outcomes"]==[c["outcome"]]
            and join["identity"]==0 and f["roots"]==[0] and f["storage"]=="accumulators"
            and (("alias" in steps)==(held and c["language"]!="go"))
            and f["site"]["byteOffset"]==dict(start=c["start"],end=c["end"])
            and f["openParameters"]==len(set(c["pieces"]) & {"x","y"}))


pair = Pair(groups=groups,options=dict(storage="accumulators"),queue=base.QUEUE,label=base.calls.label,
            witness=witness,root=ROOT,sources=(__file__,base.__file__,base.ROOT/"checks.json"))
collect,observations = pair.collect,pair.observations

if __name__=="__main__":
    print(observations())
