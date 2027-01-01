"""The same counted-position questions through a relation with explicit column names."""
import re

from . import pen_tail_study as initial, site_trial
from .replay import _check
from .scaling import HERE

ROOT = HERE/"results"/"pen_sql"
OPTIONS = dict(initial.OPTIONS,entry="sheet",dialect="postgresql",nulls="excluded")
QUEUE,MODELS = initial.QUEUE,initial.MODELS
RULES = {"mark-sql":"invocation"}


def render(bindings,count,tail):
    # Rename every local consistently. Host variable names can be SQL keywords.
    names = dict(x="x",y="y")

    def expression(text):
        return re.sub("[A-Za-z]+",lambda m:names[m[0]],text)

    inner = "paper AS sheet(x, y)"
    ctes = []
    for i,(name,expr) in enumerate(bindings):
        label,local = f"layer{i}",f"k{i}"
        columns = ", ".join([*names.values(),expression(expr)+" AS "+local])
        ctes.append(label+" AS (SELECT "+columns+" FROM "+inner+")")
        names[name] = local
        inner = label
    head = ("WITH "+", ".join(ctes)+" " if ctes else "")+"SELECT "
    args = ["8",expression(count)]+[str(11+i) for i in range(tail)]
    call = "mark("+", ".join(args)+")"
    return head+call+" FROM "+inner+";",len(head.encode()),len((head+call).encode())


def tasks():
    rows,seen = {},set()
    for split,cards in initial.deck.cards().items():
        for name,bindings,count,tail,label in cards:
            model,tests = initial._reference(bindings,count,tail,label)
            src,a,b = render(bindings,count,tail)
            _check(src not in seen and name not in rows,"duplicate position")
            seen.add(src)
            rows[name] = dict(id=name,file="Page.sql",language="sql",source=src,start=a,end=b,
                options=OPTIONS,model=model,fact="argument_relation",expected=label,split=split,
                tail=tail,tests=tests,group="protection" if label=="unknown" else "regular")
    _check(len(rows)==32,"changed panel")
    return rows


def witness(c,f):
    return (initial.witness(c,f) and f["scope"]=="sql-projection-components" and
            len(f["parameters"])==2 and f["callerCases"]==1 and not f["indexUsed"])


trial = site_trial.Trial(script=__file__,dependencies=(initial,initial.deck),models=MODELS,rules=RULES,prefix="mark",
                         queue=QUEUE,tasks=tasks,witness=witness,root=ROOT,include=lambda r:r["cwe"] is not None)
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
