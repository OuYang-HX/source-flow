"""Can a particular named input change the observer, with the rest held equal?"""
from collections import Counter
from itertools import product

from . import open_words_study as base, ribbon_fixed_cards, ribbon_flip_cards, site_trial
from .replay import _check
from .scaling import HERE

MODELS = {"ending":454,"toggle":807}
ROOT = HERE/"results"/"word_slots"
QUEUE = base.QUEUE


def _validate(model,pieces,answer):
    words = ["".join(t) for n in range(4) for t in product("a~",repeat=n)]
    seen,vary = set(),False
    for y in words:
        group = set()
        for x in words:
            text = "".join({"x":x,"y":y}.get(piece,piece) for piece in pieces)
            group.add(base._observe(model,text))
        seen.update(group)
        vary |= len(group)==2
    _check(len(seen)==2 and vary==(answer=="vary"),"counterexample to the label")


def tasks():
    rows = {}
    for model,deck in (("ending",ribbon_fixed_cards),("toggle",ribbon_flip_cards)):
        letters,alphabet,flags,transitions = base.SPECS[model]
        options = dict(model="dfa",question="changes",entry="paint",inputMask=1,selection="sequence",
                       alphabet=alphabet,letters=letters,accepting=flags,transitions=transitions,initial=0)
        for split,cards in deck.cards().items():
            _check(Counter(answer for _,answer,_ in cards)==dict(vary=3,stable=3,unknown=2),"changed balance")
            for title,answer,pieces in cards:
                guard = answer=="unknown"
                _check(guard==bool(set(pieces)&{"?","!"}) and {"x","y"}<=set(pieces),"different roles")
                if not guard:
                    _validate(model,pieces,answer)
                for lang,ext in base.syntax._EXTENSIONS.items():
                    src,a,b = base._render(lang,split=="heldout",pieces)
                    key = "-".join((lang,model,split,title))
                    rows[key] = dict(id=key,language=lang,model=model,split=split,file="Sketch."+ext,
                        source=src,start=a,end=b,fact="argument_language",options=options,
                        group="protection" if guard else "regular",
                        expected={"vary":"present","stable":"absent","unknown":"unknown"}[answer])
    _check(len(rows)==len({(c["language"],c["source"]) for c in rows.values()})==320,"duplicate positions")
    return rows


def _witness(c,f):
    return (f["inputMask"]==1 and f["usedMask"]==3 and f["outcomes"]==["mixed"]
            and f["influence"]==[c["expected"]=="present"] and f["fixedCases"][0]>=2
            and len(f["parameters"])==2 and f["entry"]["file"]==c["file"]
            and f["site"]["byteOffset"]==dict(start=c["start"],end=c["end"]))


trial = site_trial.Trial(script=__file__,dependencies=(ribbon_fixed_cards,ribbon_flip_cards,base,base.calls,
                         base.syntax,base.calls.operands_probe),models=MODELS,rules=base.calls.RULES,prefix="call",
                         queue=QUEUE,tasks=tasks,witness=_witness,root=ROOT)
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
