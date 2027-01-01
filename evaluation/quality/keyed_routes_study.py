"""Observe every visit to one labelled site inside a three-level drawing."""
from collections import Counter

from . import key_route_cards as deck,key_route_oracle as reference,numbered_boards as boards
from . import option_delta,site_trial
from .replay import _check
from .scaling import HERE

ROOT = HERE/"results"/"keyed_routes"
MODELS = dict(routes=None)
QUEUE = "handle-state"
LANGS = boards.syntax._EXTENSIONS
RULES = {"site-"+ext:{"python":"call","java":"method_invocation"}.get(lang,"call_expression")
         for lang,ext in LANGS.items()}
OPTIONS = dict(model="keyed",branches="zero-tests",entry="paint",use="mark",allowed=2,
               transitions={"verify":[1,1],"revoke":[0,0]})


def tasks():
    rows = {}
    for split,cards in deck.cards().items():
        counts = Counter()
        for name,root,middle,leaf,trace in cards:
            actual,states,visits = reference.oracle(root,middle,leaf)
            _check(actual==trace,"different board route "+name+" "+actual)
            expected = "unknown" if trace=="?" else "present" if "1" in trace else "absent"
            counts[expected] += 1
            for lang,ext in LANGS.items():
                s,a,b = boards.render(lang,[("show","k",leaf),("layer","a b",middle),("paint","x y",root)],"mark(k)")
                key = "-".join((lang,split,name))
                rows[key] = dict(id=key,file="Sketch."+ext,source=s,language=lang,start=a,end=b,split=split,
                    fact="handle_state",options=OPTIONS,trace=trace,states=states,visits=visits,
                    model="routes",expected=expected,group="protection" if trace=="?" else "regular")
        _check(counts==dict(present=4,absent=4,unknown=2),"changed route balance")
    _check(len(rows)==len({(r["language"],r["source"]) for r in rows.values()})==200,"duplicate board")
    return rows


def witness(c,f):
    return (f["site"]["byteOffset"]==dict(start=c["start"],end=c["end"]) and f["inputs"]==4
            and f["matching"]==[i for i,v in enumerate(c["trace"]) if v=="1"] and f["visits"]==c["visits"]
            and f["stateMasks"]==c["states"] and f["model"]=="keyed")


trial = site_trial.Trial(script=__file__,dependencies=(deck,reference,boards,boards.syntax,option_delta),
            models=MODELS,rules=RULES,prefix="site",queue=QUEUE,tasks=tasks,
            witness=witness,root=ROOT,include=lambda row:False)
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
