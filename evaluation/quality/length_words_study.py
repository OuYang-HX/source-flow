"""Exhaust the permitted words independently of the finite-state implementation."""
from itertools import product
import json
import operator

from . import guard_words_study as base, site_trial
from .replay import _check, _json
from .scaling import HERE

ROOT, QUEUE = HERE/"results"/"length_words", base.QUEUE
MODELS = {"units":135,"edge":193}
OPTIONS = {
    "units":dict(model="dfa",alphabet="🌱",letters="aé🌱",initial=0,accepting="01",
                 transitions=[[1,0],[1,1]],selection="sequence",question="possible",conditions="lengths"),
    "edge":dict(model="text",letters="a",entry="paint",inputMask=1,selection="sequence",
                question="changes",conditions="lengths")}
OPS = {"==":operator.eq,"!=":operator.ne,"<":operator.lt,"<=":operator.le,">":operator.gt,">=":operator.ge}
REVERSE = {"==":"==","!=":"!=","<":">","<=":">=",">":"<",">=":"<="}
# A common upper bound is part of the source expression on every ordinary row.
DECK = {
    "calibration": [(1,"<",1),(2,"==",1),(3,"==",2),(4,"==",4),
                    (4,">=",2),(4,">",1),(2,"!=",1),(4,"<=",3)],
    "heldout": [(4,">=",4),(3,">",2),(3,"==",0),(4,"==",1),
                (4,"<",3),(3,"<=",1),(4,"!=",0),(4,">",0)]}


def unit(lang):
    return {"python":"scalar","go":"utf8"}.get(lang,"utf16")


def measure(lang,word):
    if lang=="python":
        return len(word)
    if lang=="go":
        return len(word.encode())
    return len(word.encode("utf-16-le"))//2


def label(model,lang,bound,op,threshold):
    if not op:
        return "unknown",None
    # Every character takes at least one unit, so no admissible word is omitted.
    words = ["".join(chars) for n in range(bound+1) for chars in product(OPTIONS[model]["letters"],repeat=n)]
    admitted = {word for word in words if measure(lang,word)<=bound and OPS[op](measure(lang,word),threshold)}
    _check(admitted,"infeasible registered exercise")
    if model=="units":
        flags = {"🌱" in x for x in admitted}
        outcome = "mixed" if len(flags)==2 else "always" if True in flags else "never"
        return ("present" if True in flags else "absent"),outcome
    # y is unchanged between observations. The count of x is enough, since
    # concatenating the same suffix preserves distinct x values.
    return ("present","variable") if len(admitted)>1 else ("absent","stable")


def render(lang,held,model,bound,op,threshold):
    py,go = lang=="python",lang=="go"
    src,a,b = base.base._render(lang,held,["x","y"] if model=="edge" else ["x","x"])
    call = src[a:b]
    size = "len(x)" if py or go else "x.length()" if lang=="java" else "x.length"
    if op:
        signal = REVERSE[op] if held else op
        if not (py or go or lang=="java") and signal in ("==","!="):
            signal += "="
        other = f"{threshold} {signal} {size}" if held else f"{size} {signal} {threshold}"
    else:
        other = ("uncertain(x)" if threshold else "measure(x)") + " > 0"
    gate = f"({size} <= {bound})" + (" and " if py else " && ") + f"({other})"
    if py:
        block = "if not ("+gate+"):\n        return\n    "+call if held else "if "+gate+":\n        "+call
    else:
        end = "" if go else ";"
        expr = "!("+gate+")" if held else gate
        if not go:
            expr = "("+expr+")"
        block = "if "+expr+" {\n        "+("return" if held else call)+end+"\n    }"
        if held:
            block += "\n    "+call+end
    src = src[:a]+block+src[b+int(not (py or go)):]
    pos = src.encode().rindex(call.encode())
    return src,pos,pos+len(call.encode())


def tasks():
    rows = {}
    for split,deck in DECK.items():
        for model,options in OPTIONS.items():
            for i,(bound,op,threshold) in enumerate(deck+[(3,None,0),(4,None,1)]):
                for lang in sorted(base.LANGS):
                    key = f"{lang}-{split}-{model}-{i}"
                    expected,outcome = label(model,lang,bound,op,threshold)
                    src,a,b = render(lang,split=="heldout",model,bound,op,threshold)
                    rows[key] = dict(id=key,language=lang,model=model,split=split,expected=expected,
                        group="regular" if op else "protection",outcome=outcome,source=src,
                        start=a,end=b,file="Sketch."+base.base.syntax._EXTENSIONS[lang],
                        fact="argument_language",options=options)
    _check(len(rows)==len({(c["language"],c["source"]) for c in rows.values()})==280,
           "repeated source or changed length denominator")
    return rows


def witness(c,f):
    return (f["outcomes"]==[c["outcome"]] and f["guardTests"]==2 and f["feasible"]>0
            and f["conditions"]=="lengths" and f["lengthUnit"]==unit(c["language"])
            and f["site"]["byteOffset"]==dict(start=c["start"],end=c["end"])
            and (c["model"]!="edge" or f["cardinality"]==[1 if c["expected"]=="absent" else 2]))


class Trial(site_trial.Trial):
    def layer(self,scores):
        return _json([dict(r,previous="pair" if r["cwe"]==193 else "fact")
                      for r in json.loads(super().layer(scores))])


trial = Trial(script=__file__,dependencies=(base,base.base,base.base.calls,base.base.syntax),
              models=MODELS,rules=base.base.calls.RULES,prefix="call",queue=QUEUE,
              tasks=tasks,witness=witness,root=ROOT)
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
