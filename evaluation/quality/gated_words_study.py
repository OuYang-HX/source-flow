"""Hand-labelled call pairs with a condition on the first formal and output on the second."""
from collections import Counter
from itertools import product

from . import gated_letters as cards, guard_words_study as base, site_trial
from .replay import _check
from .scaling import HERE

ROOT = HERE/"results"/"gated_words"
MODELS = {"caption":None}
QUEUE,RULES,LANGS = base.QUEUE,base.base.calls.RULES,base.LANGS


def _examples(first,second,test,label,data,guard):
    words = ["".join(w) for n in range(5) for w in product("ab",repeat=n)]
    op,needle = test
    def accepts(w):
        if op=="len":
            return len(w)==needle
        if op=="eq":
            return w==needle
        return {"starts":w.startswith,"ends":w.endswith}[op](needle)
    def mask(tokens):
        return int("x" in tokens)+2*int("y" in tokens)
    _check((data,guard)==(mask(second),mask(first)),"dependency labels disagree")
    maximum = 0
    for y in words:
        seen = set()
        for x in words:
            vals = dict(x=x,y=y)
            if accepts("".join(vals.get(k,k) for k in first)):
                seen.add("".join(vals.get(k,k) for k in second))
        maximum = max(maximum,min(2,len(seen)))
    _check(maximum==label,"short captions contradict the independent labels")


def _render(lang,held,first,second,test):
    op,value = test
    py,go,java = lang=="python",lang=="go",lang=="java"
    def expr(pieces):
        return " + ".join(k if k in ("x","y") else '"'+k+'"' for k in pieces)
    call,entry = "draw(title)","album("+expr(first)+", "+expr(second)+")"
    eq = " == " if py or go or java else " === "
    if op=="len":
        guard = ("len(flag)" if py or go else "flag.length()" if java else "flag.length")+eq+str(value)
    elif op=="eq":
        guard = 'flag.equals("'+value+'")' if java else 'flag'+eq+'"'+value+'"'
    elif go:
        guard = "strings."+("HasPrefix" if op=="starts" else "HasSuffix")+'(flag, "'+value+'")'
    else:
        guard = "flag."+op+("with" if py else "With")+'("'+value+'")'
    if held:
        guard = ("not " if py else "!")+"("+guard+")"
    if py:
        src = ("def album(flag, title):\n    if "+guard+":\n        "+("return\n    " if held else "")+
               call+"\n\ndef paint(x, y):\n    "+entry+"\n")
    else:
        pre,post = "",""
        if go:
            pre = "package sketch\n"+('import "strings"\n' if "strings." in guard else "")
        if java:
            pre,post = "class Sketch {\n","}\n"
        def fn(name,args):
            def param(p):
                if go:
                    return p+" string"
                if java:
                    return "String "+p
                return p if lang=="javascript" else p+": string"
            prefix = "func " if go else "void " if java else "function "
            suffix = "" if go or java or lang=="javascript" else ": void"
            return prefix+name+"("+", ".join(map(param,args))+")"+suffix+" {\n"
        eol = "\n" if go else ";\n"
        condition = guard if go else "("+guard+")"
        stmt = "    if "+condition+" {\n        "+("return" if held else call)+eol+"    }\n"
        src = (pre+fn("album",("flag","title"))+stmt+("    "+call+eol if held else "")+"}\n"+
               fn("paint",("x","y"))+"    "+entry+eol+"}\n"+post)
    start = src.encode().index(call.encode())
    return src,start,start+len(call)


def tasks():
    options = dict(selection="sequence",model="text",question="changes",entry="paint",inputMask=1,
                   letters="ab",conditions="lengths",guardInputs="parameters")
    rows = {}
    for split,deck in cards.decks().items():
        _check(Counter(c[4] for c in deck)=={0:2,1:4,2:4},"changed balance")
        for title,first,second,test,label,data,guard in deck:
            _examples(first,second,test,label,data,guard)
            for lang in sorted(LANGS):
                src,a,b = _render(lang,split=="heldout",first,second,test)
                key = "-".join((lang,split,title))
                rows[key] = dict(id=key,language=lang,file="Sketch."+base.base.syntax._EXTENSIONS[lang],
                                 model="caption",split=split,source=src,start=a,end=b,fact="argument_language",
                                 options=options,expected=("unknown","absent","present")[label],label=label,
                                 data=data,guard=guard,group="regular" if label else "protection")
    _check(len(rows)==len({(r["language"],r["source"]) for r in rows.values()})==140,"duplicate captions")
    return rows


def witness(c,f):
    return (f.get("cardinality")==[c["label"]] and f.get("guardMasks")==[c["guard"]]
            and f.get("dataMasks")==[c["data"]] and f.get("callerCases")==1
            and f["site"]["byteOffset"]==dict(start=c["start"],end=c["end"]))


trial = site_trial.Trial(script=__file__,dependencies=(cards,base,base.base,base.base.calls,base.base.syntax),
                         models=MODELS,rules=RULES,prefix="call",queue=QUEUE,tasks=tasks,witness=witness,
                         root=ROOT,include=lambda _:False)
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
