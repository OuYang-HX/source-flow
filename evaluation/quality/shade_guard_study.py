"""An explicit shade range at an integer argument or a SQL filter."""
from collections import Counter
from . import shade_guard_cards, site_trial
from .replay import _check
from .scaling import HERE

ROOT = HERE/"results"/"shade_guard"
MODELS = dict(window=839)
HEADS = dict(java=("java","class Swatch { static void draw(int x)"),
             python=("py","def draw(x):"),javascript=("js","function draw(x)"),
             go=("go","package swatch\nfunc draw(x int)"),rust=("rs","fn draw(x:i32)"),
             c=("c","void draw(int x)"),cpp=("cpp","void draw(int x)"),
             sql=("sql","SELECT x FROM swatch "))
HEADS.update({lang:(ext,"function draw(x:number):void")
              for lang,ext in (("typescript","ts"),("tsx","tsx"),("arkts","ets"))})
RULES = {"site-"+ext:{"java":"method_invocation","py":"call","sql":"where"}.get(ext,"call_expression")
         for ext,_ in HEADS.values()}


def evaluate(expr,x):
    op,*parts = expr
    if op=="not":
        return not evaluate(parts[0],x)
    if op in ("and","or"):
        a,b = (evaluate(item,x) for item in parts)
        return a and b if op=="and" else a or b
    a,b = [x if term=="x" else term for term in parts]
    return {"<":a<b,"<=":a<=b,">":a>b,">=":a>=b,"!=":a!=b,"==":a==b}[op]


def render(lang,expr):
    words = dict(python=("and","or","not "),sql=("AND","OR","NOT ")).get(lang,("&&","||","!"))

    def condition(expr):
        op = expr[0]
        if op=="other":
            return "ink(x)"
        if op=="not":
            return words[2]+"("+condition(expr[1])+")"
        if op in ("and","or"):
            token = words[0 if op=="and" else 1]
            return f"({condition(expr[1])}) {token} ({condition(expr[2])})"
        if lang=="sql":
            op = {"==":"=","!=":"<>"}.get(op,op)
        return f"{expr[1]} {op} {expr[2]}"

    _,head = HEADS[lang]
    pred = condition(expr)
    if lang=="sql":
        text = "WHERE "+pred
        prefix,suffix = head,";"
    else:
        text = "emit(x)"
        if lang=="python":
            prefix,suffix = head+"\n    if "+pred+":\n        ","\n"
        else:
            if lang not in ("go","rust"):
                pred = "("+pred+")"
            prefix = head+" {\n    if "+pred+" {\n        "
            suffix = ";\n    }\n}\n"+("}\n" if lang=="java" else "")
    start = len(prefix.encode())
    return prefix+text+suffix,start,start+len(text.encode())


def tasks():
    counts,rows = Counter(),{}
    for split,name,condition,accepted in shade_guard_cards.cards():
        values = None
        if accepted is not None:
            values = [x for a,b in accepted for x in range(a,b+1)]
            _check(values and max(values)<=7 and values==[i for i in range(-12,16) if evaluate(condition,i)],
                   "hand-labelled interval disagreement")
        label = "unknown" if values is None else "present" if min(values)<0 else "absent"
        counts[split,label] += 1
        for lang,(ext,_) in HEADS.items():
            source,start,end = render(lang,condition)
            opt = dict(selection="where",column="x") if lang=="sql" else dict(selection="argument",argument=0)
            opt.update(minParameter=-12,maxParameter=15,minAllowed=0,maxAllowed=7)
            key = "-".join((split,name,lang))
            rows[key] = dict(id=key,file="Swatch."+ext,language=lang,source=source,start=start,end=end,
                             model="window",split=split,options=opt,fact="guarded_range",expected=label,
                             values=values,group="regular" if accepted is not None else "protection")
    _check(counts=={(split,label):n for split in ("calibration","heldout")
          for label,n in (("present",4),("absent",4),("unknown",2))},"changed sizes")
    _check(len(rows)==len({(r["language"],r["source"]) for r in rows.values()})==220,"repeated example")
    return rows


def witness(c,f):
    values = c["values"]
    return (f["site"]["byteOffset"]==dict(start=c["start"],end=c["end"])
            and f["reached"]==len(values) and f["below"]==sum(i<0 for i in values)
            and f["above"]==0 and f["minimum"]==min(values) and f["maximum"]==max(values))


trial = site_trial.Trial(script=__file__,dependencies=(shade_guard_cards,),models=MODELS,rules=RULES,
        prefix="site",queue="guarded-range",tasks=tasks,witness=witness,root=ROOT,
        include=lambda row:row["language"]!="java")
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
