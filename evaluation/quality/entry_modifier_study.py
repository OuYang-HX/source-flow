"""Invocation paths to local Java declarations. All methods are inert text."""
from collections import Counter

from . import site_trial
from .replay import _check
from .scaling import HERE

ROOT = HERE/"results"/"entry_modifier"
MODELS = {"bridge":111,"monitor":None}
RULES = {"call-java":"method_invocation"}
QUEUE = "call-contexts"

# layout, declaration has the requested modifier, shortest distance, extra syntax
DECKS = {
    "calibration":[("inline",True,0,"private"),("one",True,1,""),("two",True,2,"final"),
                   ("inline",False,0,""),("one",False,1,"public"),("detached",True,None,""),
                   ("overload",None,None,""),("deferred",None,None,""),("unknown",None,None,"")],
    "heldout":[("relay",True,2,"private"),("shortcut",True,1,"protected"),("three",True,3,"public"),
               ("relay",False,2,"private"),("three",False,3,"final"),("cycle",True,None,"private"),
               ("arity",None,None,""),("inherited",None,None,""),("peer",None,None,"")],
}


def _source(mode,held,style,has,extra):
    instance = mode=="bridge"
    prefix = "" if instance else "static "
    qualifier = "this." if held and instance else ""
    member = "native" if instance else "synchronized"
    modifiers = list(filter(None,(extra,prefix.strip(),member if has is not False else "")))
    if held:
        modifiers.reverse()
    mods = (" ".join(modifiers)+" ") if modifiers else ""
    target = mods+"void brush(int n)"+(";" if "native" in modifiers else " { }")
    if style=="unknown":
        target = target.replace("brush","dab")
    if style=="overload":
        target += "\n    "+prefix+"void brush() { }"
    call = ("other." if style=="peer" else qualifier)+"brush("+("" if style=="arity" else "2")+")"
    body = call+";"
    if style=="deferred":
        body = "Runnable task = () -> { "+body+" };"
    def fn(name,stmt):
        return "    "+prefix+"void "+name+"() { "+stmt+" }\n"
    source = "class Page"+(" extends Base" if style=="inherited" else "")+" {\n    "+target+"\n"
    if style=="inline":
        source += fn("paint",body)
    else:
        if style=="peer":
            source += "    "+prefix+"Page other;\n"
        source += fn("end",body+(" wrap();" if style=="cycle" else ""))
        if style in ("two","relay","three","shortcut","cycle"):
            source += fn("wrap",qualifier+"end();")
        if style=="three":
            source += fn("outer","wrap();")
        first = {"two":"wrap();","relay":qualifier+"wrap();","three":"outer();",
                 "shortcut":"wrap(); end();","cycle":"","detached":""}.get(style,"end();")
        source += fn("paint",first)
    source += "}\n"
    a = source.encode().rindex(call.encode())
    return source,a,a+len(call),target,modifiers


def tasks():
    rows = {}
    for mode in MODELS:
        opts = dict(model="entry-declaration",entry="paint",modifier="synchronized")
        if mode=="bridge":
            opts.update(receiver="exact",modifier="native")
        for split,deck in DECKS.items():
            counts = Counter()
            for ordinal,(style,same,hops,extra) in enumerate(deck):
                src,a,b,target,mods = _source(mode,split=="heldout",style,same,extra)
                key = "-".join((mode,split,style,str(ordinal)))
                expected = "unknown" if same is None else "present" if same and hops is not None else "absent"
                counts[expected] += 1
                rows[key] = dict(id=key,file="Page.java",language="java",model=mode,source=src,
                                 start=a,end=b,split=split,options=opts,fact="call_contexts",
                                 expected=expected,same=same,hops=hops,modifiers=sorted(mods),target=target,
                                 group="protection" if same is None else "regular")
            _check(counts==dict(present=3,absent=3,unknown=3),"changed modifier balance")
    _check(len(rows)==len({c["source"] for c in rows.values()})==36,"duplicate modifier questions")
    return rows


def witness(c,f):
    point = f["declaration"]["byteOffset"]
    return (f["site"]["byteOffset"]==dict(start=c["start"],end=c["end"])
            and f["modifierMatch"] is c["same"] and f["linked"] is (c["hops"] is not None)
            and f["hops"]==c["hops"] and f["modifiers"]==c["modifiers"]
            and f["hasBody"] is ("native" not in c["modifiers"])
            and c["source"].encode()[point["start"]:point["end"]]==c["target"].encode())


trial = site_trial.Trial(script=__file__,dependencies=(),models=MODELS,rules=RULES,prefix="call",
                         queue=QUEUE,tasks=tasks,witness=witness,root=ROOT,include=lambda r:r["cwe"] is not None)
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
