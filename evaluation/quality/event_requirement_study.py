"""Whole marker calls under nine declared studio protocols. Never execute a snippet."""
import re

from . import (call_observations as calls, gouache_cases, palette_proof_cards, palette_route_cards,
               palette_stage_cards, site_trial)
from .replay import _check
from .scaling import HERE

ROOT = HERE/"results"/"event_requirement"
QUEUE = "event-requirement"
MODULES = (palette_route_cards,palette_stage_cards,palette_proof_cards)
TABLES = {name:t for m in MODULES for name,t in m.TABLES.items()}
MODELS = {name:t["cwe"] for name,t in TABLES.items()}
RULES = calls.RULES


def _spell(lang, value):
    if lang=="python":
        return {"true":"True","false":"False"}.get(value,value.replace("!","not "))
    if lang=="c":
        return {"true":"1","false":"0"}.get(value,value)
    return value


def render(lang, sequence):
    ext,head = gouache_cases._HEADERS[lang]
    py = lang=="python"
    rows = {"go":["package sketch"],"java":["class Studio {"]}.get(lang,[])
    rows.append(head)
    eol = "" if py or lang=="go" else ";"

    def emit(flag, body):
        line = body+eol
        if flag and py:
            line = "if "+_spell(lang,flag)+": "+line
        elif flag:
            test = _spell(lang,flag)
            if lang not in {"go","rust"}:
                test = "("+test+")"
            line = "if "+test+" { "+line+" }"
        rows.append("    "+line)

    if re.search(r"\bu\b",sequence):
        init = {"go":"u := x","rust":"let mut u = x","c":"_Bool u = x","cpp":"bool u = x",
                "python":"u = x","java":"boolean u = x","javascript":"let u = x"}.get(lang,"let u: boolean = x")
        emit("",init)
        emit("y","u = "+_spell(lang,"!u"))
    for word in sequence.split():
        flag,_,step = word.rpartition("?")
        action,_,arg = step.partition(":")
        emit(flag,action if action=="return" else action+"("+_spell(lang,arg)+")")
    emit("","show()")
    if not py:
        rows.append("}")
    if lang=="java":
        rows.append("}")
    src = "\n".join(rows)+"\n"
    start = src.encode().index(b"show()")
    return "Studio."+ext,src,start,start+6


def tasks():
    rows = {}
    for model,t in TABLES.items():
        for lang in gouache_cases._HEADERS:
            options = dict(target="show",initial=t["initial"],events=t["events"],allowed=t["allowed"])
            if lang=="javascript":
                options["booleanInputs"] = True
            for i,(seq,labels) in enumerate(t["rows"]):
                file,src,a,b = render(lang,seq)
                bad = [r for r,s in enumerate(labels) if s.isdigit() and int(s) not in t["allowed"]]
                group = "protection" if labels=="????" else "regular"
                answer = "unknown" if group=="protection" else "present" if bad else "absent"
                rows[f"{model}-{lang}-{i}"] = dict(model=model,language=lang,file=file,source=src,
                        start=a,end=b,labels=labels,bad=bad,fact="event_requirement",options=options,
                        expected=answer,split="calibration" if i<6 else "heldout",group=group)
    _check(len(rows)==1080 and len({r["source"]+r["file"] for r in rows.values()})==1080,"duplicate program")
    return rows


def witness(c, f):
    labels = c["labels"]
    if (f["inputs"]!=4 or f["reached"]!=[i for i,r in enumerate(labels) if r!="-"]
            or f["violations"]!=c["bad"] or f["site"]["byteOffset"]!=dict(start=c["start"],end=c["end"])):
        return False
    options = c["options"]
    names = sorted(options["events"])
    for i,target in enumerate(labels):
        if target=="-":
            continue
        state = options["initial"]
        for item in f["events"]:
            span = item["site"]["byteOffset"]
            code = c["source"].encode()[span["start"]:span["end"]].decode()
            name = names[item["action"]]
            if not code.startswith(name+"("):
                return False
            table = options["events"][name]
            if i in item["on"] or i in item["off"]:
                if isinstance(table[0],list):
                    table = table[int(i in item["on"])]
                state = table[state]
        if state != int(target):
            return False
    return True


trial = site_trial.Trial(script=__file__, dependencies=(*MODULES,gouache_cases,calls),
                         models=MODELS,rules=RULES,prefix="call",queue=QUEUE,tasks=tasks,
                         witness=witness,root=ROOT)
register, capture, observations = trial.register, trial.capture, trial.observations

if __name__=="__main__":
    trial.main()
