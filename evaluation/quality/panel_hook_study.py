"""Reaching a parent implementation before each normal return."""
from . import panel_hook_cards as deck, site_trial
from .replay import _check
from .scaling import HERE

ROOT = HERE/"results"/"panel_hook"
MODELS = dict(required=103,partial=None)
QUEUE = "class-hierarchy"
RULES = {"type-java":"class_declaration"}
POLICY = dict(model="parentCall",base="PanelBase",method="draw",arity=1)


def tasks():
    rows,seen = {},set()
    for split,cards in deck.cards().items():
        for name,prefix,selected,suffix,trace in cards:
            src = prefix+selected+suffix
            _check(trace in ("00","01","10","11","?") and src not in seen
                   and name not in rows and src.count(selected)==1,"invalid selection")
            seen.add(src)
            rows[name] = dict(id=name,model="partial" if trace in ("01","10") else "required",
                file="Page.java",language="java",source=src,start=len(prefix.encode()),end=len((prefix+selected).encode()),
                fact="class_hierarchy",options=POLICY,trace=trace,split=split,
                expected="unknown" if trace=="?" else "present" if "1" in trace else "absent",
                group="protection" if trace=="?" else "regular")
    _check(len(rows)==24 and sum(c["model"]=="partial" for c in rows.values())==6,"changed tasks")
    return rows


def witness(c,f):
    hook = f["hook"]
    return (f["site"]["byteOffset"]==dict(start=c["start"],end=c["end"]) and f["derived"]
            and hook["inputs"]==2 and hook["target"]["file"]==c["file"]
            and hook["missing"]==[i for i,b in enumerate(c["trace"]) if b=="1"]
            and (c["trace"]=="11" or hook["override"] and hook["calls"]))


trial = site_trial.Trial(script=__file__,dependencies=(deck,),models=MODELS,rules=RULES,prefix="type",
                         queue=QUEUE,tasks=tasks,witness=witness,root=ROOT,include=lambda r:r["cwe"] is not None)
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
