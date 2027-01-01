"""Does moving two words together change the observed caption?"""
from collections import Counter

from . import guard_words_study as base, joint_ribbon_cards, site_trial, option_delta
from .replay import _check
from .scaling import HERE

ROOT = HERE/"results"/"joint_words"
MODELS = {"coupled":None}
QUEUE = base.QUEUE
OPTIONS = dict(model="text",entry="paint",inputMask=3,selection="sequence",identity="joint",
               conditions="local",question="changes",letters="ab")


def _guard(choices,parts,label):
    if choices is None:
        _check(label=="unknown","unexpected protection")
        return "?"
    _check(len(choices)==2 and all(a!=b for a,b in zip(*choices,strict=True)),"uncoupled inputs")
    outcomes = set()
    tests = []
    for x,y in choices:
        _check(set(x+y)<=set("ab"),"input outside supplied letters")
        values = dict(x=x,y=y)
        outcomes.add("".join(values.get(p,p) for p in parts))
        tests.append(("and",("eq","x",x),("eq","y",y)))
    _check(label==("vary" if len(outcomes)>1 else "stable"),"different complete text")
    return ("or",*tests)


def tasks():
    rows = {}
    for split,cards in joint_ribbon_cards.cards().items():
        _check(Counter(c[1] for c in cards)==dict(vary=4,stable=4,unknown=2),"different labels")
        for title,label,choices,pieces in cards:
            test = _guard(choices,pieces,label)
            for lang in sorted(base.LANGS):
                src,a,b = base._render(lang,split=="heldout",test,pieces)
                key = "-".join((lang,split,title))
                rows[key] = dict(id=key,language=lang,model="coupled",split=split,
                    file="Sketch."+base.base.syntax._EXTENSIONS[lang],source=src,start=a,end=b,
                    fact="argument_language",options=OPTIONS,group="protection" if choices is None else "regular",
                    expected={"vary":"present","stable":"absent","unknown":"unknown"}[label])
    _check(len(rows)==len({(c["language"],c["source"]) for c in rows.values()})==140,"duplicated ribbons")
    return rows


def witness(c,f):
    changes = c["expected"]=="present"
    return (f["model"]=="text" and f["inputMask"]==3 and f["usedMask"]==3 and f["guardTests"]==4
            and f["identity"]=="joint" and f["outcomes"]==["variable" if changes else "stable"]
            and f["influence"]==[changes] and f["cardinality"]==[2 if changes else 1] and f["feasible"]==2
            and f["site"]["byteOffset"]==dict(start=c["start"],end=c["end"]))


trial = site_trial.Trial(script=__file__,dependencies=(joint_ribbon_cards,option_delta,base,base.base,
                         base.base.calls,base.base.syntax,base.base.calls.operands_probe),
                         models=MODELS,rules=base.base.calls.RULES,prefix="call",queue=QUEUE,tasks=tasks,
                         witness=witness,root=ROOT,include=lambda row:False)
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
