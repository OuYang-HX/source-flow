"""Project a single demand argument against a positional suffix of variable width."""
import ast
from itertools import product
from operator import add, sub, mul

from . import pen_tail_cards as deck, pen_tail_sources as source, site_trial
from .replay import _check
from .scaling import HERE

ROOT = HERE/"results"/"pen_tail"
LANGS = dict(java="java",js="javascript",ts="typescript",tsx="tsx",ets="arkts",py="python",
             c="c",cpp="cpp",rs="rust",go="go")
RULES = {"mark-"+k:{"java":"method_invocation","py":"call"}.get(k,"call_expression") for k in LANGS}
MODELS = {"quantity":234,"nonnegative":None}
OPTIONS = dict(model="tail",countIndex=1,fixed=2,unit=2,extra=1,minParameter=0,maxParameter=3)
QUEUE = "argument-relation"


def _value(n,env):
    if isinstance(n,ast.Name):
        return env[n.id]
    if isinstance(n,ast.Constant):
        _check(type(n.value) is int,"integer expected")
        return n.value
    _check(isinstance(n,ast.BinOp),"unsupported hand label")
    op = {ast.Mult:mul,ast.Add:add,ast.Sub:sub}[type(n.op)]
    return op(_value(n.left,env),_value(n.right,env))


def _reference(bindings,count,tail,label):
    if label=="unknown":
        return "quantity",None
    assignments = [(name,ast.parse(expr,mode="eval").body) for name,expr in bindings]
    final = ast.parse(count,mode="eval").body
    counts = []
    for x,y in product(range(4),repeat=2):
        env = dict(x=x,y=y)
        for name,expr in assignments:
            _check(name not in env,"duplicate local")
            env[name] = _value(expr,env)
        counts.append(_value(final,env))
    tests = [min(counts)>=0,2*max(counts)+1<=tail]
    _check(label==("absent" if all(tests) else "present"),"inconsistent label")
    return ("quantity" if tests[0] else "nonnegative"),tests


def tasks():
    rows,seen = {},set()
    for split,cards in deck.cards().items():
        for name,bindings,count,tail,label in cards:
            model,tests = _reference(bindings,count,tail,label)
            for ext,lang in LANGS.items():
                src,a,b = source.render(ext,bindings,count,tail)
                key = lang+"-"+name
                _check(key not in rows and (ext,src) not in seen and src.encode()[a:b].startswith(b"mark("),
                       "duplicate or shifted position")
                seen.add((ext,src))
                rows[key] = dict(id=key,file="Page."+ext,language=lang,source=src,start=a,end=b,
                    options=OPTIONS,model=model,fact="argument_relation",expected=label,split=split,
                    tail=tail,tests=tests,group="protection" if label=="unknown" else "regular")
    _check(len(rows)==320 and sum(c["model"]=="quantity" for c in rows.values())==290,"changed panel")
    return rows


def witness(c,f):
    root, = f["roots"]
    p = f["nodes"][root]["site"]["byteOffset"]
    start = c["start"]+len(b"mark(8, ")
    return (f["model"]=="tail" and f["tests"]==[c["tests"]] and f["axes"]==["count","remaining"]
            and f["tail"]["fixed"]==2 and f["tail"]["countIndex"]==1
            and len(f["tail"]["positions"])==2+c["tail"] and p["start"]==start
            and f["site"]["byteOffset"]==dict(start=c["start"],end=c["end"]))


trial = site_trial.Trial(script=__file__,dependencies=(deck,source),models=MODELS,rules=RULES,prefix="mark",
                         queue=QUEUE,tasks=tasks,witness=witness,root=ROOT,include=lambda r:r["cwe"] is not None)
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
