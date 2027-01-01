"""Two independent brushes sharing tickets, before each move in a schedule."""
from collections import Counter

from . import brush_schedule_cards as deck, brush_schedule_oracle as reference
from . import brush_pair_sources, helper_local_cases, site_trial
from .replay import _check
from .scaling import HERE

ROOT = HERE/"results"/"callback_schedule"
MODELS = dict(blocked=None,access=None)
LANGS = helper_local_cases._EXTENSIONS
RULES = {"site-"+ext:{"python":"call","java":"method_invocation"}.get(lang,"call_expression")
         for lang,ext in LANGS.items()}


def tasks():
    rows = {}
    for query in MODELS:
        options = dict(model="callback-schedule",query=query,branches="zero-tests",register="listen",
                       read="look",write="mark",enter="cover",leave="uncover")
        for split,cards in deck.cards(query).items():
            counts = Counter()
            for name,first,second,trace in cards:
                actual,pairs = reference.oracle(first,second,query)
                _check(actual==trace,"different scheduling label "+name+" "+actual)
                expected = "unknown" if trace=="?" else "present" if "1" in trace else "absent"
                counts[expected] += 1
                for lang,ext in LANGS.items():
                    s,a,b = brush_pair_sources.render(lang,first,second,True,split=="heldout")
                    key = "-".join((lang,query,split,name))
                    rows[key] = dict(id=key,file="Sketch."+ext,source=s,language=lang,start=a,end=b,split=split,
                        fact="call_contexts",options=options,trace=trace,pairs=pairs,model=query,expected=expected,
                        group="protection" if trace=="?" else "regular")
            _check(counts==dict(present=4,absent=4,unknown=2),"changed schedule balance")
    _check(len(rows)==len({(r["language"],r["source"]) for r in rows.values()})==400,"duplicate schedule")
    return rows


def witness(c,f):
    return (f["site"]["byteOffset"]==dict(start=c["start"],end=c["end"]) and f["inputs"]==4
            and f["matching"]==[i for i,v in enumerate(c["trace"]) if v=="1"]
            and f["witnesses"]==c["pairs"] and f["query"]==c["model"])


trial = site_trial.Trial(script=__file__,dependencies=(deck,reference,brush_pair_sources,helper_local_cases),
            models=MODELS,rules=RULES,prefix="site",queue="call-contexts",tasks=tasks,
            witness=witness,root=ROOT,include=lambda row:False)
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
