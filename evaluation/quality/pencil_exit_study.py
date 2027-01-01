"""One drawing cursor acquisition selected across all ordinary exits."""
from itertools import product

from . import helper_local_cases, pencil_exit_cards as deck, pencil_exit_sources as source, site_trial
from .replay import _check
from .scaling import HERE

ROOT = HERE/"results"/"pencil_exit"
MODELS = dict(cursor=619)
LANGS = helper_local_cases._EXTENSIONS
RULES = {"site-"+ext:{"python":"call","java":"method_invocation"}.get(lang,"call_expression")
         for lang,ext in LANGS.items()}
OPTIONS = dict(model="release-exit",branches="zero-tests",acquire="issue",release="retire",use="color")
QUEUE = "handle-state"


def oracle(steps,p,q):
    # Independent finite ownership inventory, no parsing of the rendered programs.
    values,closed = {},set()

    def walk(items):
        for op in items:
            if type(op) is tuple:
                guard,left,right = op
                flag = p if guard[0]=="p" else q
                if walk(left if int(guard[1])==flag else right):
                    return True
            elif op=="first":
                values["x"] = 1
            elif op=="second":
                values["y"] = 2
            elif op in ("alias","copy"):
                values["z" if op=="alias" else "w"] = values["x"]
            elif op=="return":
                return True
            else:
                key,target,*rest = op.split()
                if key=="set":
                    values[target] = values[rest[0]]
                elif key in ("close","finish"):
                    closed.add(values[target])
                else:
                    _check(key=="use" and target in values,"unrecognized operation")
        return False

    exited = walk(steps)
    return ("-" if "x" not in values else "0" if 1 in closed else "1"),exited


def tasks():
    rows,seen = {},set()
    for split,cards in deck.cards().items():
        for name,steps,trace in cards:
            returns = []
            if trace!="?":
                outcomes = [oracle(steps,*flags) for flags in product((0,1),repeat=2)]
                _check(trace=="".join(v for v,_ in outcomes),"inconsistent ownership label")
                returns = [i for i,(_,early) in enumerate(outcomes) if early]
            for lang,ext in LANGS.items():
                s,a,b = source.render(lang,steps)
                _check((lang,s) not in seen and s.encode()[a:b]==b"issue(1)","duplicate or shifted input")
                seen.add((lang,s))
                key = lang+"-"+name
                rows[key] = dict(id=key,file="Sketch."+ext,source=s,language=lang,start=a,end=b,split=split,
                    fact="handle_state",options=OPTIONS,trace=trace,returns=returns,model="cursor",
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
