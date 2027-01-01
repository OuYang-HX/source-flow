"""Local mutable array identities across two hand-off boundaries."""
from collections import Counter
from . import mixed_sites, swatch_handoffs
from .replay import _check
from .scaling import HERE

ROOT = HERE/"results"/"native_sharing"
MODELS = dict(argument=374, **{"return":375})
LANGS = ("c","cpp")
RULES = {role+"-"+lang:"call_expression" if role=="argument" else "return_statement"
         for role in MODELS for lang in LANGS}


def render(role,lines,expr):
    call = role=="argument"
    head = "void draw(void)" if call else "int *draw(void)"
    decls = ["static int base[3]={1,2,3};","static int other[3]={1,2,3};","static int third[3]={3,4,5};"]
    step = f"emit({expr})" if call else f"return {expr};"
    prefix = head+" {\n    "+"\n    ".join(decls+list(lines))+"\n    "
    source = prefix+step+(";" if call else "")+"\n}\n"
    start = len(prefix.encode())
    return source,start,start+len(step.encode())


def tasks():
    rows = {}
    counts = Counter()
    for split,name,lines,expr,shared in swatch_handoffs.cards():
        expected = "unknown" if shared is None else "present" if shared else "absent"
        counts[split,expected] += 1
        for role in MODELS:
            options = dict(origin="base",selection=role)
            if role=="argument":
                options.update(argument=0)
            source,start,end = render(role,lines,expr)
            for lang in LANGS:
                key = "-".join((role,split,name,lang))
                rows[key] = dict(id=key,file="Draw."+lang,language=lang,source=source,start=start,end=end,
                                 split=split,model=role,options=options,fact="object_sharing",expected=expected,
                                 group="regular" if shared is not None else "protection")
    _check(counts=={(split,label):size for split in ("calibration","heldout")
                    for label,size in (("present",4),("absent",4),("unknown",2))},"changed card labels")
    _check(len(rows)==len({(c["language"],c["source"]) for c in rows.values()})==80,"repeated swatch record")
    return rows


def witness(c,f):
    shared = c["expected"]=="present"
    return (f["site"]["byteOffset"]==dict(start=c["start"],end=c["end"])
            and f["selection"]==c["model"] and f.get("argument")==c["options"].get("argument")
            and f["relation"]==("same" if shared else "separate")
            and (f["roots"][0]==f["roots"][1]) is shared and bool(f["shared"]) is shared)


trial = mixed_sites.MixedSites(script=__file__,dependencies=(mixed_sites,swatch_handoffs),
        models=MODELS,rules=RULES,prefix=None,queue="object-sharing",tasks=tasks,witness=witness,root=ROOT)
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
