"""The same arithmetic inventory through explicit PostgreSQL floating casts."""
from . import precision_study as base, site_trial
from .replay import _check
from .scaling import HERE

ROOT = HERE/"results"/"precision_sql"
MODELS,QUEUE = base.MODELS,base.QUEUE
RULES = {"site-sql":"statement"}


def render(bits,expr):
    kind = "real" if bits==32 else "double precision"
    columns = []

    def lower(tree):
        if isinstance(tree,str):
            alias = f"hue{len(columns)}"
            columns.append(f"CAST({tree} AS {kind}) AS {alias}")
            return alias
        op,*children = tree
        parts = list(map(lower,children))
        if op=="bad":
            return f"mist({parts[0]})"
        if op=="copy":
            return f"CAST({parts[0]} AS {kind})"
        symbol = {"mix":"+","fade":"*"}.get(op,op)
        _check(symbol in ("+","-","*","/") and len(parts)==2,"unsupported arithmetic")
        return f"({parts[0]} {symbol} {parts[1]})"

    term = lower(expr)
    head = "-- 绘画课 · 配色\n"
    stmt = ("WITH paints AS (SELECT "+", ".join(columns)+"),\n"
            "     colors AS (SELECT "+term+" AS tint FROM paints)\n"
            "SELECT tint AS point FROM colors")
    return head+stmt+";\n",len(head.encode()),len((head+stmt).encode())


def tasks():
    rows,seen = {},{}
    for split,deck in base.cards.cards().items():
        for name,expr,tol,label in deck:
            for bits in (32,64):
                mode = base.MODES[bits,tol]
                proof = [] if label is None else base.oracle.compare(expr,bits,tol)[1]
                s,a,b = render(bits,expr)
                entry = seen.setdefault(s,(split,set()))
                _check(entry[0]==split and mode not in entry[1],"duplicate or split leak")
                entry[1].add(mode)
                key = mode+"-"+name
                options = dict(model="binary-error",index=0,format="binary"+str(bits),tolerance=tol,
                               selection="columns",dialect="postgresql")
                rows[key] = dict(id=key,file="Sketch.sql",source=s,language="sql",start=a,end=b,
                    split=split,fact="argument_policy",options=options,proof=proof,model=mode,
                    expected="unknown" if label is None else "present" if label else "absent",
                    group="protection" if label is None else "regular")
    _check(len(rows)==56,"changed SQL rounding panel")
    return rows


def witness(c,f):
    return f["selection"]=="columns" and f["dialect"]=="postgresql" and base.witness(c,f)


trial = base.Trial(script=__file__,dependencies=(base,base.cards,base.oracle),models=MODELS,
                   rules=RULES,prefix="site",queue=QUEUE,tasks=tasks,witness=witness,root=ROOT)
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
