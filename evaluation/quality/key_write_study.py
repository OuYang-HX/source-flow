"""Hand-traced key selection on the object that reaches a drawing call."""
from itertools import combinations, product

from . import key_write_cards as slots, board_write_cards as board, key_write_sources as source
from . import helper_local_cases, site_trial
from .replay import _check
from .scaling import HERE

ROOT = HERE/"results"/"key_write"
MODELS = dict(slot=914,batch=915)
LANGS = {k:v for k,v in helper_local_cases._EXTENSIONS.items() if k not in ("c","cpp","rust")}
RULES = {"site-"+ext:{"python":"call","java":"method_invocation"}.get(lang,"call_expression")
         for lang,ext in LANGS.items()}
QUEUE = "object-contract"


def options(role):
    second = ["fill"] if role=="slot" else ["fill","tag"]
    return dict(model="write-keys",index=0,allowedKeys=["rim","fill"],
                keyInputs=[dict(index=0,values=["rim","edge"]),dict(index=1,values=second)],
                flow=dict(helpers="direct",booleanInputs=[2]))


def sample(steps,a,b,p):
    # Track the complete sequence of keys for each allocation, including overwrites.
    log = [[],[]]
    aliases = dict(x=0,y=1,z=0)
    names = dict(k=a,h=b,a=a,b=b)
    def walk(rows):
        for step in rows:
            if type(step) is tuple:
                flag,yes,no = step
                _check(flag=="p","unsupported flag")
                if walk(yes if p else no):
                    return True
            elif step=="return":
                return True
            else:
                op,lhs,rhs,*tail = step.split()
                if op=="move":
                    aliases[lhs] = aliases[rhs]
                elif op=="key":
                    names[lhs] = names.get(rhs,rhs)
                else:
                    _check(op in ("put","send","pair") and (op=="pair")==bool(tail),"unsupported write")
                    log[aliases[lhs]].extend(names.get(k,k) for k in (rhs,*tail))
        return False
    return None if walk(steps) else log[aliases["x"]]


def oracle(steps,role):
    axes = [item["values"] for item in options(role)["keyInputs"]]
    assignments = list(product(*axes,(False,True)))
    histories = [sample(steps,*row) for row in assignments]
    atoms,rows = {},[]
    for seq in histories:
        rows.append(None if seq is None else [atoms.setdefault(key,len(atoms)) for key in seq])
    admitted = [key in ("rim","fill") for key in atoms]
    pairs = []
    for a,b in combinations(range(len(histories)),2):
        if assignments[a][-1]!=assignments[b][-1] or histories[a] is None or histories[b] is None:
            continue
        _check(len(histories[a])==len(histories[b]),"unexpected conditional write length")
        if any(x!=y and {x,y}-{"rim","fill"} for x,y in zip(histories[a],histories[b],strict=True)):
            pairs.append([a,b])
    _check(any(v is not None for v in rows),"no reached write sample")
    if role=="batch":
        _check(any(len(v or [])>=2 for v in rows),"missing multiple writes")
    return dict(rows=rows,admitted=admitted,pairs=pairs)


def tasks():
    rows,seen = {},set()
    for model,deck in (("slot",slots),("batch",board)):
        call = {"slot":b"showSlot(x)","batch":b"showBoard(x)"}[model]
        for split,cards in deck.cards().items():
            for name,steps,label in cards:
                proof = None if label is None else oracle(steps,model)
                _check(label is None or bool(proof["pairs"]) is label,"inconsistent label "+name)
                for lang,ext in LANGS.items():
                    s,a,b = source.render(lang,steps,model)
                    _check((lang,s) not in seen and s.encode()[a:b]==call,"duplicate or shifted input")
                    seen.add((lang,s))
                    key = lang+"-"+model+"-"+name
                    rows[key] = dict(id=key,file="Sketch."+ext,source=s,language=lang,start=a,end=b,split=split,
                        fact="object_contract",options=options(model),model=model,proof=proof,
                        expected="unknown" if label is None else "present" if label else "absent",
                        group="protection" if label is None else "regular")
    _check(len(rows)==336,"changed panel")
    return rows


def witness(c,f):
    proof = c["proof"]
    keys = [[event["key"] for event in row["events"]] if row["reached"] else None for row in f["routes"]]
    return (f["site"]["byteOffset"]==dict(start=c["start"],end=c["end"]) and f["admitted"]==proof["admitted"]
            and keys==proof["rows"] and (f["witness"] in proof["pairs"] if proof["pairs"] else f["witness"] is None))


trial = site_trial.Trial(script=__file__,dependencies=(slots,board,source,helper_local_cases),models=MODELS,
            rules=RULES,prefix="site",queue=QUEUE,tasks=tasks,witness=witness,root=ROOT)
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
