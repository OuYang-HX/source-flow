"""Before and after the explicit compact interval option, with unchanged loop captures."""
from . import paired_sites, strip_interval_cards as deck, strip_loop_study as short
from .replay import _check, _json
from .scaling import HERE

ROOT = HERE/"results"/"strip_interval"


def groups():
    small = short.tasks()
    out = {"short":list(small.values())}
    for split,cards in deck.cards().items():
        out[split] = []
        for title,model,expected,highest,first,low,high,*spec in cards:
            _check(high-low>=999 and expected in ("present","absent","unknown"), "short interval or bad label")
            opts = dict(model=model,minParameter=low,maxParameter=high)
            if model=="inputLimit":
                opts["maximum"] = 3000
            for ext,lang in short.LANGS.items():
                src,a,b = short.render(ext,*spec)
                out[split].append(dict(id=lang+"-"+title,model=model,language=lang,file="Page."+ext,source=src,
                           start=a,end=b,expected=expected,highest=highest,first=first,
                           fact="loop_progress",options=opts,group="protection" if expected=="unknown" else "regular"))
    _check(len(out["short"])==480 and len(out["calibration"])==len(out["heldout"])==100,"missing interval")
    return out


def witness(c,f):
    if f.get("summary")!="ranges":
        return "counts" in c and short.witness(c,f)
    if f["model"]!=c["model"] or f["site"]["byteOffset"]!=dict(start=c["start"],end=c["end"]):
        return False
    current = c["options"]["minParameter"]
    decoded = []
    for lo,hi,a,b,d in f["segments"]:
        if not (current==lo<=hi and d>0):
            return False
        if "counts" in c:
            decoded.extend((a*i+b)//d for i in range(lo,hi+1))
        current = hi+1
    if current!=c["options"]["maxParameter"]+1:
        return False
    if "counts" in c:
        return decoded==list(c["counts"])
    return f["highestFinite"]==c["highest"] and f["firstRepeatingInput"]==c["first"]


trial = paired_sites.Pair(groups=groups,options=dict(summary="ranges"),queue=short.QUEUE,witness=witness,
                          label=lambda c:"loop-"+c["file"].rsplit(".",1)[-1],root=ROOT,
                          sources=(__file__,deck.__file__,short.__file__,short.strip_action_cards.__file__,
                                   short.strip_limit_cards.__file__))
collect,observations = trial.collect,trial.observations
