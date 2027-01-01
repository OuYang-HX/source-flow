"""Exact text change under a fixed second input, with independent observations."""
from collections import Counter
from itertools import product

from . import guard_words_study as base, text_caption_cards, text_format_cards, site_trial
from .replay import _check
from .scaling import HERE

ROOT = HERE/"results"/"exact_words"
MODELS = {"format":134,"caption":1230}
QUEUE = base.QUEUE
OPTIONS = dict(model="text",entry="paint",inputMask=1,selection="sequence",
               conditions="local",question="changes",letters="ab")


def _vary(test,pieces):
    words = ["".join(w) for n in range(4) for w in product("ab",repeat=n)]
    texts,changed = set(),False
    for y in words:
        seen = set()
        for x in words:
            values = dict(x=x,y=y)
            if base._passes(test,values):
                seen.add("".join(values.get(part,part) for part in pieces))
        changed |= len(seen)>1
        texts.update(seen)
    _check(texts,"no feasible witness")
    return changed,len(texts)>1


def tasks():
    rows = {}
    for model,deck in (("format",text_format_cards),("caption",text_caption_cards)):
        for split,group in deck.cards().items():
            _check(Counter(t[1] for t in group)==dict(vary=3,stable=3,unknown=2),"different balance")
            other = 0
            for title,label,condition,pieces in group:
                guard = label=="unknown"
                _check(guard==("?" in repr(condition)),"changed protection")
                if not guard:
                    _check({"x","y"}<=set(pieces),"missing an origin")
                    varies,global_change = _vary(condition,pieces)
                    _check(varies==(label=="vary"),"short words contradict the label")
                    other += int(global_change and not varies)
                for lang in sorted(base.LANGS):
                    src,a,b = base._render(lang,split=="heldout",condition,pieces)
                    key = "-".join((lang,model,split,title))
                    rows[key] = dict(id=key,language=lang,model=model,split=split,
                        file="Sketch."+base.base.syntax._EXTENSIONS[lang],source=src,start=a,end=b,
                        fact="argument_language",options=OPTIONS,group="protection" if guard else "regular",
                        expected={"vary":"present","stable":"absent","unknown":"unknown"}[label])
            _check(other>=2,"missing a dependency on the fixed input")
    _check(len(rows)==len({(c["language"],c["source"]) for c in rows.values()})==224,"duplicated text probes")
    return rows


def _witness(c,f):
    changes = c["expected"]=="present"
    return (f["model"]=="text" and f["inputMask"]==1 and f["usedMask"]==3 and f["guardTests"]>0
            and f["outcomes"]==["variable" if changes else "stable"] and f["influence"]==[changes]
            and f["cardinality"]==[2 if changes else 1] and f["feasible"]>=1
            and f["site"]["byteOffset"]==dict(start=c["start"],end=c["end"]))


trial = site_trial.Trial(script=__file__,dependencies=(text_format_cards,text_caption_cards,base,base.base,
                         base.base.calls,base.base.syntax,base.base.calls.operands_probe),
                         models=MODELS,rules=base.base.calls.RULES,prefix="call",queue=QUEUE,tasks=tasks,
                         witness=_witness,root=ROOT)
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
