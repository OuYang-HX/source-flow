"""Two independently delivered brush inputs. Exhaustive finite representatives."""
from collections import Counter
from itertools import product

from . import brush_lock_cards, brush_pause_cards, brush_pair_sources, helper_local_cases, site_trial
from .replay import _check
from .scaling import HERE

ROOT = HERE/"results"/"callback_overlap"
MODELS = dict(mask=432,locks=366)
LANGS = helper_local_cases._EXTENSIONS
RULES = {"site-"+ext:{"python":"call","java":"method_invocation"}.get(lang,"call_expression")
         for lang,ext in LANGS.items()}
QUEUE = "call-contexts"
ALIASES = {"dab":"write","see":"read","quiet":"pause","openup":"resume","hold":"take","freepen":"drop"}


def run(steps,v,locks):
    held,reads,ordinal = set(),[],0
    def walk(items):
        nonlocal ordinal
        for item in items:
            if type(item) is tuple:
                guard,a,b = item
                if walk(a if int(guard[1])==int(v!=0) else b):
                    return True
            elif item=="return":
                return True
            else:
                name,arg = item.split()
                op = ALIASES.get(name,name)
                _check(arg=="v" or arg in tuple("0123456789"),"resource outside small representative set")
                key = v if arg=="v" else int(arg)
                if op in ("write","read"):
                    reads.append((ordinal,op,key,held.copy()))
                elif op=="fog" or arg=="v":
                    raise LookupError
                elif locks:
                    if op=="take" and key not in held:
                        held.add(key)
                    elif op=="drop" and key in held:
                        held.remove(key)
                    else:
                        raise LookupError
                elif op=="pause":
                    held.add(key)
                elif op=="resume":
                    held.discard(key)
                else:
                    raise ValueError("invalid masking action")
                ordinal += 1
        return False
    walk(steps)
    if locks and held:
        raise LookupError
    return reads


def oracle(left,right,locks):
    # Include every printed key plus two fresh, possibly distinct, nonzero inputs.
    try:
        a,b = ([run(steps,v,locks) for v in range(12)] for steps in (left,right))
    except LookupError:
        return "?",[]
    witnesses = []
    for first,second in product(((0,),range(1,12)),repeat=2):
        pairs = set()
        for x,y in product(first,second):
            for (i,m,k,h),(j,n,l,g) in product(a[x],b[y]):
                if k==l and "write" in (m,n) and (not h.intersection(g) if locks else 9 not in h):
                    pairs.add((i,j))
        witnesses.append(list(min(pairs)) if pairs else None)
    return "".join("1" if pair else "0" for pair in witnesses),witnesses


def tasks():
    rows = {}
    for mode,deck in (("locks",brush_lock_cards),("mask",brush_pause_cards)):
        options = dict(model="callback-overlap",protection=mode,branches="zero-tests",register="listen",
                       read="look",write="mark",enter="cover",leave="uncover")
        for split,cards in deck.cards().items():
            counts = Counter()
            for name,first,second,trace in cards:
                actual,pairs = oracle(first,second,mode=="locks")
                _check(actual==trace,"different access label "+name+" "+actual)
                expected = "unknown" if trace=="?" else "present" if "1" in trace else "absent"
                counts[expected] += 1
                for lang,ext in LANGS.items():
                    s,a,b = brush_pair_sources.render(lang,first,second,mode=="locks",split=="heldout")
                    key = "-".join((lang,mode,split,name))
                    rows[key] = dict(id=key,file="Sketch."+ext,source=s,language=lang,start=a,end=b,split=split,
                        fact="call_contexts",options=options,trace=trace,pairs=pairs,model=mode,expected=expected,
                        group="protection" if trace=="?" else "regular")
            _check(counts==dict(present=4,absent=4,unknown=2),"changed overlap balance")
    _check(len(rows)==len({(r["language"],r["source"]) for r in rows.values()})==400,"duplicate pair")
    return rows


def witness(c,f):
    return (f["site"]["byteOffset"]==dict(start=c["start"],end=c["end"]) and f["inputs"]==4
            and f["matching"]==[i for i,v in enumerate(c["trace"]) if v=="1"]
            and f["witnesses"]==c["pairs"] and f["protection"]==c["model"])


def include(row):
    return row["language"] in ({"c","cpp"} if row["cwe"]==432 else {"java","c","cpp","rust","go","python"})


trial = site_trial.Trial(script=__file__,dependencies=(brush_lock_cards,brush_pause_cards,brush_pair_sources,
                         helper_local_cases),models=MODELS,rules=RULES,prefix="site",queue=QUEUE,tasks=tasks,
                         witness=witness,root=ROOT,include=include)
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
