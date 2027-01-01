"""One selected drawing callback across mutually feasible registrations."""
from itertools import product

from . import helper_local_cases, ribbon_callback_cards as deck, ribbon_callback_sources as source, site_trial
from .replay import _check
from .scaling import HERE

ROOT = HERE/"results"/"ribbon_callback"
MODELS = dict(signals=831)
LANGS = helper_local_cases._EXTENSIONS
RULES = {"site-"+ext:{"python":"call","java":"method_invocation"}.get(lang,"call_expression")
         for lang,ext in LANGS.items()}
OPTIONS = dict(model="shared-callback",register="listen",branches="zero-tests")
QUEUE = "call-contexts"


def oracle(steps,p,q):
    # Interpretation is independent of grammar, references and helper resolution.
    channels = set()
    selected = False

    def walk(items):
        nonlocal selected
        for op in items:
            if type(op) is tuple:
                guard,left,right = op
                flag = p if guard[0]=="p" else q
                if walk(left if int(guard[1])==flag else right):
                    return True
            elif op=="observe":
                selected = True
                channels.add(2)
            elif op=="return":
                return True
            else:
                key,ch = op.split()
                if key in ("ink","send","relay"):
                    channels.add(int(ch))
                else:
                    _check(key in ("wash","other"),"unrecognized operation")
        return False

    exited = walk(steps)
    return ("-" if not selected else "1" if len(channels)>1 else "0"),exited


def tasks():
    rows,seen = {},set()
    for split,cards in deck.cards().items():
        for name,steps,trace in cards:
            returns = []
            if trace!="?":
                outcomes = [oracle(steps,*flags) for flags in product((0,1),repeat=2)]
                _check(trace=="".join(v for v,_ in outcomes),"inconsistent callback label")
                returns = [i for i,(_,early) in enumerate(outcomes) if early]
            for lang,ext in LANGS.items():
                s,a,b = source.render(lang,steps)
                _check((lang,s) not in seen and s.encode()[a:b]==(
                    b"listen(2, Sketch::ink)" if lang=="java" else b"listen(2, ink)"),"duplicate or shifted input")
                seen.add((lang,s))
                key = lang+"-"+name
                rows[key] = dict(id=key,file="Sketch."+ext,source=s,language=lang,start=a,end=b,split=split,
                    fact="call_contexts",options=OPTIONS,trace=trace,returns=returns,model="signals",
                    expected="unknown" if trace=="?" else "present" if "1" in trace else "absent",
                    group="protection" if trace=="?" else "regular")
    _check(len(rows)==240,"changed panel")
    return rows


def witness(c,f):
    return (f["site"]["byteOffset"]==dict(start=c["start"],end=c["end"]) and f["inputs"]==4
            and f["reached"]==[i for i,v in enumerate(c["trace"]) if v!="-"]
            and f["matching"]==[i for i,v in enumerate(c["trace"]) if v=="1"]
            and sorted(i for p in f["paths"] if p["exit"] is not None for i in p["rows"])==c["returns"])


trial = site_trial.Trial(script=__file__,dependencies=(deck,source,helper_local_cases),models=MODELS,
            rules=RULES,prefix="site",queue=QUEUE,tasks=tasks,witness=witness,root=ROOT)
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
