"""One boolean valuation drives every local write and helper invocation."""
from . import ink_route_cards as deck, ink_route_sources as source, paired_sites
from .replay import _check, _json
from .scaling import HERE

ROOT = HERE/"results"/"ink_route"
LANGS = dict(java="java",go="go",js="javascript",ts="typescript",tsx="tsx",ets="arkts",py="python")
SCHEMA = {"type":"object","required":["ink"],"properties":{"ink":{"type":"string","minLength":1}}}
LAYOUT = {"java":"java-collections","go":"go-composite"}
FLOW = {"helpers":"direct","booleanInputs":[0,1]}


def groups():
    out = {}
    unique = set()
    for split,rows in deck.cards().items():
        cases = out[split] = []
        for title,steps,target,expected in rows:
            _check(expected=="?" or len(expected)==4 and set(expected)<=set("01-") and expected!="----","bad trace")
            for ext,lang in LANGS.items():
                src,a,b = source.render(ext,steps,target)
                _check((lang,src) not in unique and src.encode()[a:b]==("draw("+target+")").encode(),
                       "duplicate or shifted call")
                unique.add((lang,src))
                options = dict(index=0,schema=SCHEMA)
                if ext in LAYOUT:
                    options["layout"] = LAYOUT[ext]
                cases.append(dict(id=lang+"-"+title,language=lang,file="Page."+ext,source=src,start=a,end=b,
                        expected="unknown" if expected=="?" else "present" if "1" in expected else "absent",
                        fact="value_schema",trace=expected,options=options,
                        group="protection" if expected=="?" else "regular"))
    _check(len(out["calibration"])==len(out["heldout"])==84,"changed populations")
    return out


def witness(c,f):
    if f["site"]["byteOffset"]!=dict(start=c["start"],end=c["end"]):
        return False
    if "flow" not in f:
        return c["trace"]==("0000" if f["valid"] else "1111")
    return (f["flow"]==FLOW and f["inputs"]==4 and
            f["reached"]==[i for i,x in enumerate(c["trace"]) if x!="-"] and
            f["matching"]==[i for i,x in enumerate(c["trace"]) if x=="1"])


trial = paired_sites.Pair(groups=groups,options=dict(flow=FLOW),queue="value-schema",witness=witness,
                          label=lambda c:"call-"+c["file"].rsplit(".",1)[-1],root=ROOT,
                          sources=(__file__,deck.__file__,source.__file__))
collect,observations = trial.collect,trial.observations
