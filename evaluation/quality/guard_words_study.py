"""Explicit path conditions on short drawing captions, independent labels."""
from collections import Counter
from itertools import product

from . import open_words_study as base, ribbon_guard_edges, ribbon_guard_symbols, site_trial
from .replay import _check
from .scaling import HERE

ROOT = HERE/"results"/"guard_words"
MODELS = {"line":117,"zero":158,"mark":790,"start":1236}
LETTERS = {"line":"\nab","zero":"\0ab","mark":"~a","start":"=a"}
QUEUE = base.QUEUE
LANGS = set(base.syntax._EXTENSIONS)-{"c","cpp","rust"}


def _passes(test,values):
    op,*args = test
    if op in ("and","or","not"):
        flags = [_passes(child,values) for child in args]
        return not flags[0] if op=="not" else (all if op=="and" else any)(flags)
    slot,needle = args
    word = values[slot]
    return {"eq":word==needle,"contains":needle in word,
            "starts":word.startswith(needle),"ends":word.endswith(needle)}[op]


def _examples(model,test,pieces,outcome):
    letters = LETTERS[model]
    short = ["".join(t) for n in range(4) for t in product(letters,repeat=n)]
    observed,plain = set(),set()
    for x,y in product(short,repeat=2):
        values = dict(x=x,y=y)
        text = "".join(values.get(k,k) for k in pieces)
        wanted = text.startswith("=") if model=="start" else letters[0] in text
        plain.add(wanted)
        if _passes(test,values):
            observed.add(wanted)
    _check(observed==({False,True} if outcome=="mixed" else {False}),"label contradicted by short words")
    return plain=={False,True}


def _render(lang,held,test,pieces):
    python,go = lang=="python",lang=="go"
    def expression(p):
        if p=="?":
            return "uncertain()"
        op,*args = p
        if op=="not":
            return ("not " if python else "!")+"("+expression(args[0])+")"
        if op in ("and","or"):
            token = op if python else "&&" if op=="and" else "||"
            return "("+(" "+token+" ").join(map(expression,args))+")"
        slot,value = args
        literal = '"'+value+'"'
        if op=="eq" and lang!="java":
            return "("+slot+(" == " if python or go else " === ")+literal+")"
        if python:
            if op=="contains":
                return "("+literal+" in "+slot+")"
            method = op+"with"
        elif go:
            fn = {"starts":"HasPrefix","ends":"HasSuffix","contains":"Contains"}[op]
            return "strings."+fn+"("+slot+", "+literal+")"
        else:
            method = {"starts":"startsWith","ends":"endsWith","eq":"equals",
                      "contains":"contains" if lang=="java" else "includes"}[op]
        return slot+"."+method+"("+literal+")"
    src,a,b = base._render(lang,False,pieces)
    call,expr = src[a:b],expression(("not",test) if held else test)
    if python:
        stmt = "if "+expr+":\n        "+("return\n    " if held else "")+call
    else:
        if not go:
            expr = "("+expr+")"
        eol = "" if go else ";"
        inner = "return" if held else call
        stmt = "if "+expr+" {\n        "+inner+eol+"\n    }"+("\n    "+call+eol if held else "")
    src = src[:a]+stmt+src[b+int(not (python or go)):]
    if go and "strings." in expr:
        src = src.replace("package sketch\n",'package sketch\nimport "strings"\n')
    start = src.encode().rindex(call.encode())
    return src,start,start+len(call.encode())


def tasks():
    groups = ribbon_guard_edges.cards() | ribbon_guard_symbols.cards()
    _check(set(groups)=={(m,s) for m in MODELS for s in ("calibration","heldout")},"changed models")
    rows = {}
    for (model,split),cards in groups.items():
        letters = LETTERS[model]
        first = model=="start"
        options = dict(selection="sequence",question="possible",model="dfa",conditions="local",
                       alphabet=letters[0],letters=letters,initial=0,accepting="010" if first else "01",
                       transitions=[[1,2],[1,1],[2,2]] if first else [[1,0],[1,1]])
        _check(Counter(r[1] for r in cards)==dict(mixed=2,never=2,unknown=2),"different balance")
        for title,outcome,test,pieces in cards:
            guard = outcome=="unknown"
            _check(guard==("?" in repr(test)),"different protection")
            mixed = False if guard else _examples(model,test,pieces,outcome)
            for lang in sorted(LANGS):
                src,a,b = _render(lang,split=="heldout",test,pieces)
                key = "-".join((lang,model,split,title))
                rows[key] = dict(id=key,language=lang,model=model,split=split,file="Sketch."+base.syntax._EXTENSIONS[lang],
                                 source=src,start=a,end=b,fact="argument_language",options=options,
                                 expected={"mixed":"present","never":"absent","unknown":"unknown"}[outcome],
                                 group="protection" if guard else "regular",outcome=outcome,plainMixed=mixed)
    _check(len(rows)==len({(c["language"],c["source"]) for c in rows.values()})==336,"duplicate ribbons")
    return rows


def _witness(c,f):
    return (f["outcomes"]==[c["outcome"]] and f["callerCases"]==1 and f["conditions"]=="local"
            and f["site"]["byteOffset"]==dict(start=c["start"],end=c["end"])
            and f["guardTests"]>=1 and 1<=f["feasible"]<=f["combinations"])


trial = site_trial.Trial(script=__file__,dependencies=(ribbon_guard_edges,ribbon_guard_symbols,base,base.calls,
                         base.syntax,base.calls.operands_probe),models=MODELS,rules=base.calls.RULES,prefix="call",
                         queue=QUEUE,tasks=tasks,witness=_witness,root=ROOT)
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
