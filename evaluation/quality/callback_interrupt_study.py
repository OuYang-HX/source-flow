"""Brush event intervals and interruptions in a small drawing class."""
from collections import Counter

from . import brush_update_cards as updates, brush_active_cards as active, brush_interrupt_oracle as reference
from . import brush_pair_sources, helper_local_cases, site_trial
from .replay import _check
from .scaling import HERE

ROOT = HERE/"results"/"callback_interrupt"
MODELS = dict(update=364,active=828)
LANGS = helper_local_cases._EXTENSIONS
RULES = {"site-"+ext:{"python":"call","java":"method_invocation"}.get(lang,"call_expression")
         for lang,ext in LANGS.items()}


def tasks():
    rows = {}
    for query,deck in (("update",updates),("active",active)):
        roles = dict(read="look",write="mark") if query=="update" else dict(open="look",close="mark")
        options = dict(model="callback-interrupt",query=query,branches="zero-tests",register="listen",
                       enter="cover",leave="uncover",**roles)
        for split,cards in deck.cards().items():
            counts = Counter()
            for name,first,second,trace in cards:
                actual,pairs,windows = reference.oracle(first,second,query)
                _check(actual==trace,"different interruption label "+name+" "+actual)
                expected = "unknown" if trace=="?" else "present" if "1" in trace else "absent"
                counts[expected] += 1
                for lang,ext in LANGS.items():
                    s,a,b = brush_pair_sources.render(lang,first,second,False,split=="heldout")
                    key = "-".join((lang,query,split,name))
                    rows[key] = dict(id=key,file="Sketch."+ext,source=s,language=lang,start=a,end=b,split=split,
                        fact="call_contexts",options=options,trace=trace,pairs=pairs,windows=windows,model=query,expected=expected,
                        group="protection" if trace=="?" else "regular")
            _check(counts==dict(present=4,absent=4,unknown=2),"changed schedule balance")
    _check(len(rows)==len({(r["language"],r["source"]) for r in rows.values()})==400,"duplicate interruption")
    return rows


def witness(c,f):
    return (f["site"]["byteOffset"]==dict(start=c["start"],end=c["end"]) and f["inputs"]==4
            and f["matching"]==[i for i,v in enumerate(c["trace"]) if v=="1"]
            and f["witnesses"]==c["pairs"] and f["windows"]==c["windows"] and f["query"]==c["model"])


trial = site_trial.Trial(script=__file__,dependencies=(updates,active,reference,brush_pair_sources,helper_local_cases),
            models=MODELS,rules=RULES,prefix="site",queue="call-contexts",tasks=tasks,
            witness=witness,root=ROOT,include=lambda row:row["language"] in ("c","cpp"))
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
