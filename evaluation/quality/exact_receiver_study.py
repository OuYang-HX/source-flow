"""Frozen Java instance-method replay and independent dispatch exclusions."""
from collections import Counter

from . import gated_words_study as base, site_trial
from .replay import _check
from .scaling import HERE

ROOT = HERE/"results"/"exact_receiver"
QUEUE = base.QUEUE
RULES = {"call-java":base.RULES["call-java"]}
MODELS = {"caption":None}


def tasks():
    rows = {}
    for key,c in base.tasks().items():
        if c["language"]!="java":
            continue
        plain = c["source"]
        head,tail = plain.split("void paint(")
        explicit = head+"void paint("+tail.replace("album(","this.album(")
        options = dict(c["options"],receiver="exact")
        variants = dict(original=plain,current=explicit)
        if c["group"]=="regular":
            variants.update(overload=plain[:-2]+"void album(int i) { }\n}\n",
                            receiver=plain.replace("void paint(","Sketch peer;\nvoid paint(")
                                          .replace("    album(","    peer.album("),
                            inherited=plain.replace("class Sketch {","class Sketch extends Frame {"),
                            deferred=plain.replace("    album(","    Runnable r = () -> album("))
        for role,src in variants.items():
            k = role+"-"+key
            a = src.encode().index(b"draw(title)")
            r = dict(c,id=k,source=src,options=options,start=a,end=a+len("draw(title)"),role=role)
            if role not in ("original","current"):
                r.update(group="protection",expected="unknown")
            rows[k] = r
    _check(len(rows)==len({r["source"] for r in rows.values()})==104,"changed dispatch cards")
    _check(Counter(c["group"] for c in rows.values())==dict(regular=32,protection=72),"changed balance")
    return rows


def witness(c,f):
    return (base.witness(c,f) and f.get("receiver")=="exact"
            and f["receiverSite"]["file"]==c["file"]
            and f["receiverSite"]["byteOffset"]==dict(start=0,end=len(c["source"].rstrip().encode())))


trial = site_trial.Trial(script=__file__,dependencies=(base,base.cards,base.base,base.base.base,
                         base.base.base.calls,base.base.base.syntax),
                         models=MODELS,rules=RULES,prefix="call",queue=QUEUE,tasks=tasks,witness=witness,
                         root=ROOT,include=lambda _:False)
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
