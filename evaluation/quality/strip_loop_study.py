"""Compare affine loop summaries with hand traces and a tiny independent stepper."""
import json
import operator

from . import site_trial, strip_action_cards, strip_limit_cards
from .replay import _check, _json
from .scaling import HERE

ROOT = HERE/"results"/"strip_loop"
MODELS = {"inputLimit":606,"recurrence":835,"operation":1050,"bodyUpdate":1095}
LANGS = dict(java="java",js="javascript",ts="typescript",tsx="tsx",ets="arkts",
             go="go",py="python",c="c",cpp="cpp",rs="rust")
RULES = {"loop-"+ext:{"go":"for_statement","rs":"while_expression"}.get(ext,"while_statement")
         for ext in LANGS}
QUEUE = "loop-progress"
OPS = dict(zip(("<","<=",">",">=","==","!="),
               (operator.lt,operator.le,operator.gt,operator.ge,operator.eq,operator.ne),strict=True))


def reference(model,start,op,stop,update,cap,action):
    def value(text,n,i):
        parts = text.split()
        def term(x):
            return n if x=="n" else i if x=="i" else int(x)
        if len(parts)==1:
            return term(parts[0])
        return {"+":operator.add,"-":operator.sub}[parts[1]](term(parts[0]),term(parts[2]))
    cells = []
    for n in range(6):
        if cap is not None and n>cap:
            cells.append(-2)
            continue
        i = value(start,n,0)
        seen = set()
        while OPS[op](i,value(stop,n,i)):
            if i in seen:
                cells.append(-1)
                break
            if len(seen)==64 or update=="change(i)":
                return "unknown",None
            seen.add(i)
            i = value(update or "i",n,i)
        else:
            cells.append(len(seen))
    actual = {c for c in cells if c!=-2}
    entered = bool(actual-{0})
    found = {"operation":action=="mark" and entered,"bodyUpdate":update is not None and entered,
             "inputLimit":len(actual)>1 and any(v<0 or v>3 for v in actual),
             "recurrence":-1 in cells}
    return ("present" if found[model] else "absent"),tuple(cells)


def render(ext,start,op,stop,update,cap,action):
    head = dict(java="class Page {\nstatic void draw(int n) {",py="def draw(n: int):",
                go="package paper\nfunc draw(n int) {",rs="fn draw(n: i32) {",
                c="void draw(int n) {",cpp="void draw(int n) {",js="function draw(n) {")
    lines = [head.get(ext,"function draw(n: number) {")]
    py = ext=="py"
    bare = ext in ("go","rs")
    end = "" if py or ext=="go" else ";"
    if cap is not None:
        cond = f"n > {cap}"
        lines.append("    if "+(cond+": return" if py else (cond if bare else "("+cond+")")+" { return"+end+" }"))
    decl = dict(py="i = ",go="i := ",rs="let mut i = ",java="int i = ",cpp="int i = ",c="int i = ")
    lines.append("    "+decl.get(ext,"let i = ")+start+end)
    test = f"i {op} {stop}"
    clause = (test+":" if py else (test if bare else "("+test+")")+" {")
    a = sum(len(s)+1 for s in lines)+4
    lines.extend(("    "+("for " if ext=="go" else "while ")+clause,"        "+action+"()"+end))
    if update:
        lines.append("        i = "+update+end)
    if not py:
        lines.append("    }")
    b = len("\n".join(lines))
    if not py:
        lines.append("}")
    if ext=="java":
        lines.append("}")
    return "\n".join(lines)+"\n",a,b


def tasks():
    rows = {}
    for deck in (strip_limit_cards,strip_action_cards):
        for split,cards in deck.cards().items():
            for title,model,expected,counts,*spec in cards:
                _check(reference(model,*spec)==(expected,counts),"inconsistent hand trace "+title)
                opts = dict(model=model,minParameter=0,maxParameter=5)
                if model=="inputLimit":
                    opts.update(maximum=3)
                if model=="operation":
                    opts.update(operation="mark")
                for ext,lang in LANGS.items():
                    src,a,b = render(ext,*spec)
                    key = "-".join((lang,split,title))
                    rows[key] = dict(id=key,model=model,language=lang,file="Page."+ext,source=src,start=a,end=b,
                                     expected=expected,counts=counts,fact="loop_progress",options=opts,split=split,
                                     group="protection" if expected=="unknown" else "regular")
    _check(len(rows)==len({(c["language"],c["source"]) for c in rows.values()})==480,"duplicate strip")
    return rows


def witness(c,f):
    return (f["model"]==c["model"] and f["counts"]==list(c["counts"])
            and f["site"]["byteOffset"]==dict(start=c["start"],end=c["end"]))


class Trial(site_trial.Trial):
    def layer(self,scores):
        values = json.loads(super().layer(scores))
        return _json([dict(r,previous="pair") if r["cwe"]==1095 else r for r in values
                      if r["cwe"] not in (835,1050) or r["language"] not in ("python","java")])


trial = Trial(script=__file__,dependencies=(strip_limit_cards,strip_action_cards),models=MODELS,rules=RULES,
              prefix="loop",queue=QUEUE,tasks=tasks,witness=witness,root=ROOT)
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
