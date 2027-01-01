"""Feasible direct and helper operations in the selected drawing callback."""

from . import helper_local_cases, pigment_callback_cards as deck, pigment_callback_sources as source, site_trial
from .replay import _check
from .scaling import HERE

ROOT = HERE/"results"/"pigment_callback"
MODELS = dict(operation=479)
LANGS = helper_local_cases._EXTENSIONS
RULES = {"site-"+ext:{"python":"call","java":"method_invocation"}.get(lang,"call_expression")
         for lang,ext in LANGS.items()}
OPTIONS = dict(model="callback-operation",operation="stamp",register="listen",branches="zero-tests")
QUEUE = "call-contexts"


def oracle(steps,flag):
    # Count direct and indirect pigment effects, stopping at the first return.
    lengths = []
    def walk(items):
        for op in items:
            if type(op) is tuple:
                guard,left,right = op
                if walk(left if int(guard[1])==flag else right):
                    return True
            elif op=="return":
                return True
            elif op!="paint":
                lengths.append({"stamp":1,"coat":2,"relay":3}[op])
        return False
    exited = walk(steps)
    return "1" if lengths else "0",exited,lengths


def tasks():
    rows,seen = {},set()
    for split,cards in deck.cards().items():
        for name,steps,trace in cards:
            returns,depths = [],[]
            if trace!="?":
                outcomes = [oracle(steps,i) for i in (0,1)]
                _check(trace=="".join(v for v,_,_ in outcomes),"inconsistent callback label")
                returns = [i for i,(_,early,_) in enumerate(outcomes) if early]
                depths = [ds for _,_,ds in outcomes]
            for lang,ext in LANGS.items():
                s,a,b = source.render(lang,steps)
                _check((lang,s) not in seen and s.encode()[a:b]==(
                    b"listen(7, Sketch::ink)" if lang=="java" else b"listen(7, ink)"),"duplicate or shifted input")
                seen.add((lang,s))
                key = lang+"-"+name
                rows[key] = dict(id=key,file="Sketch."+ext,source=s,language=lang,start=a,end=b,split=split,
                    fact="call_contexts",options=OPTIONS,trace=trace,returns=returns,depths=depths,model="operation",
                    expected="unknown" if trace=="?" else "present" if "1" in trace else "absent",
                    group="protection" if trace=="?" else "regular")
    _check(len(rows)==240,"changed panel")
    return rows


def witness(c,f):
    return (f["site"]["byteOffset"]==dict(start=c["start"],end=c["end"]) and f["inputs"]==2
            and f["reached"]==[0,1] and len(f["parameters"])==1
            and all([len(e["sites"]) for e in part["events"]]==c["depths"][i]
                    for part in f["paths"] for i in part["rows"])
            and f["matching"]==[i for i,v in enumerate(c["trace"]) if v=="1"]
            and sorted(i for p in f["paths"] if p["exit"] is not None for i in p["rows"])==c["returns"])


trial = site_trial.Trial(script=__file__,dependencies=(deck,source,helper_local_cases),models=MODELS,
            rules=RULES,prefix="site",queue=QUEUE,tasks=tasks,witness=witness,root=ROOT)
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
