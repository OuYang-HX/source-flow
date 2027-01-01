"""One labelled input contract at a whole, syntax-selected draw call."""
import json

from . import pigment_field_cards as fields, pigment_value_cards as values, site_trial
from .replay import _check
from .scaling import HERE

ROOT = HERE/"results"/"ink_shape"
MODELS = dict(missingValue=230, typeMismatch=241, valueCount=229,
              requiredKeys=233, incompleteItem=239, closedKeys=236)
SCHEMAS = dict(
    missingValue={"properties":{"shade":{"type":"string","minLength":1}}},
    typeMismatch={"properties":{"width":{"type":"integer"}}},
    valueCount={"properties":{"inks":{"type":"array","minItems":2,"maxItems":2}}},
    requiredKeys={"type":"object","required":["paper","ink"]},
    incompleteItem={"type":"array","items":{"type":"object","required":["x","y"]}},
    closedKeys={"type":"object","properties":{"tone":True,"level":True},"additionalProperties":False})
LANGS = dict(js="javascript", ts="typescript", tsx="tsx", ets="arkts", py="python")
RULES = {"call-"+ext:"call" if ext=="py" else "call_expression" for ext in LANGS}
QUEUE = "value-schema"


def literal(x, py):
    if type(x) is tuple:
        if x==("opaque",):
            return "unknownPart"
        _check(len(x)==2 and x[0]=="ref" and x[1].isidentifier(), "invalid binding")
        return x[1]
    if type(x) is list:
        return "["+", ".join(literal(v,py) for v in x)+"]"
    if type(x) is dict:
        return "{"+", ".join(json.dumps(k)+": "+literal(v,py) for k,v in x.items())+"}"
    return repr(x) if py and (x is None or type(x) is bool) else json.dumps(x,allow_nan=False)


def render(ext,bindings,expr):
    py = ext=="py"
    prefix = "".join(("" if py else "const ")+name+" = "+literal(v,py)+("" if py else ";")+"\n"
                     for name,v in bindings)
    call = "draw("+literal(expr,py)+")"
    return prefix+call+("\n" if py else ";\n"),len(prefix.encode()),len((prefix+call).encode())


def tasks():
    rows = {}
    for deck in (values, fields):
        for split,cards in deck.cards().items():
            for title,model,label,bindings,expr in cards:
                _check(model in MODELS and label in ("present","absent","unknown"), "invalid card")
                for ext,lang in LANGS.items():
                    src,a,b = render(ext,bindings,expr)
                    key = "-".join((lang,split,model,title))
                    rows[key] = dict(id=key,model=model,language=lang,file="Page."+ext,source=src,
                        start=a,end=b,fact="value_schema",options=dict(index=0,schema=SCHEMAS[model]),
                        expected=label,split=split,group="protection" if label=="unknown" else "regular")
    _check(len(rows)==len({(c["model"],c["language"],c["source"]) for c in rows.values()})==300,
           "duplicate contract and source")
    return rows


def witness(c,f):
    return (f["index"]==0 and f["valid"] is (c["expected"]=="absent")
            and f["site"]["byteOffset"]==dict(start=c["start"],end=c["end"])
            and f["argument"]["byteOffset"]==dict(start=c["start"]+5,end=c["end"]-1))


trial = site_trial.Trial(script=__file__,dependencies=(values,fields),models=MODELS,rules=RULES,prefix="call",
                         queue=QUEUE,tasks=tasks,witness=witness,root=ROOT,
                         include=lambda r:r["cwe"]!=236 or r["language"]=="arkts")
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
