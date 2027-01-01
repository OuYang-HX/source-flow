"""Caller storage compared with delivered integer arrays and explicit references."""
from collections import Counter
from . import board_handles, site_trial
from .replay import _check
from .scaling import HERE

ROOT = HERE/"results"/"fixed_handoff"
MODELS = dict(argument=374)
LANGS = {"go":"go","rust":"rs"}
RULES = {"site-"+ext:"call_expression" for ext in LANGS.values()}


def render(lang,ops,operand):
    rust = lang=="rust"

    def expression(word):
        return word.replace("&","&mut ") if rust else word

    lines = (["fn draw(){","let mut a = [1,2];"] if rust else
             ["package swatch\nfunc draw(){","a := [2]int{1,2};"])
    for name,src in ops:
        decl = f"let mut {name} = " if rust else f"{name} := "
        lines.append(decl+expression(src)+";")
    if operand=="?":
        lines.append("paint("+expression("&a")+");")
        operand = "&a"
    elif operand=="!":
        lines.append("if a[0] == 1 { a[1] = 2; }")
        operand = "a"
    text = "\n    ".join(lines)+"\n    "
    call = f"emit({expression(operand)})"
    start = len(text.encode())
    return text+call+";\n}\n",start,start+len(call.encode())


def tasks():
    rows = {}
    counts = Counter()
    for split,name,ops,operand,shared in board_handles.cards():
        expected = "unknown" if shared is None else "present" if shared else "absent"
        counts[split,expected] += 1
        for lang,ext in LANGS.items():
            source,start,end = render(lang,ops,operand)
            key = "-".join((split,name,lang))
            rows[key] = dict(id=key,file="Panel."+ext,language=lang,source=source,start=start,end=end,
                          split=split,model="argument",fact="object_sharing",expected=expected,
                          options=dict(origin="a",selection="argument",argument=0),
                          group="regular" if shared is not None else "protection")
    _check(counts=={(s,label):n for s in ("calibration","heldout")
                   for label,n in (("present",4),("absent",4),("unknown",2))},"card totals")
    _check(len(rows)==len({(r["language"],r["source"]) for r in rows.values()})==40,"repeated instance")
    return rows


def witness(c,f):
    same = c["expected"]=="present"
    return (f["site"]["byteOffset"]==dict(start=c["start"],end=c["end"])
            and f["relation"]==("same" if same else "separate")
            and (f["roots"][0]==f["roots"][1]) is same and bool(f["shared"]) is same)


trial = site_trial.Trial(script=__file__,dependencies=(board_handles,),models=MODELS,rules=RULES,prefix="site",
                         queue="object-sharing",tasks=tasks,witness=witness,root=ROOT,
                         include=lambda row:row["language"]=="rust")
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
