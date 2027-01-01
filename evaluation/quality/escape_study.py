"""Independent identities for each newly raised classroom exception."""
import json
from itertools import product
from . import escape_cards as simple, escape_cleanup_cards as cleanup, escape_sources as source
from . import helper_local_cases, site_trial
from .replay import _check, _json
from .scaling import HERE

ROOT = HERE/"results"/"escape"
MODELS = dict(origin=248)
LANGS = {k:v for k,v in helper_local_cases._EXTENSIONS.items() if k not in ("rust","go","c")}
RULES = {"site-"+ext:{"python":"call","java":"method_invocation"}.get(lang,"call_expression")
         for lang,ext in LANGS.items()}
OPTIONS = dict(model="exception-escape",branches="zero-tests")
QUEUE = "call-contexts"


def oracle(main,bridge,leaf,p,q):
    returned,entered,sent = object(),False,None

    def invoke(body,x,y):
        flags = dict(p=x,q=y) | {"0":0,"1":1}

        def block(items,caught=None):
            nonlocal entered,sent
            for step in items:
                if type(step) is tuple:
                    kind,a,b = step
                    if kind=="catch":
                        out = block(a,caught)
                        if out is not None and out is not returned:
                            out = block(b,out)
                    elif kind=="finally":
                        pending = block(a,caught)
                        out = block(b,caught) or pending
                    else:
                        out = block(a if flags[kind[0]]==int(kind[1]) else b,caught)
                elif step=="throw":
                    return object()
                elif step=="again":
                    _check(caught is not None,"rethrow without an exception")
                    return caught
                elif step=="return":
                    return returned
                elif step=="focus":
                    entered = True
                    sent = out = invoke(bridge,x,y)
                else:
                    _check(step.startswith("leaf "),"unexpected action")
                    out = invoke(leaf,*(flags[k] for k in step[5:]))
                if out is not None:
                    return out
            return None
        result = block(body)
        return None if result is returned else result

    out = invoke(main,p,q)
    mark = "-" if not entered else "1" if sent is not None and out is sent else "0"
    return mark,sent is not None,out is not None


def tasks():
    rows,seen = {},set()
    for group,deck in (("branch",simple),("cleanup",cleanup)):
        for split,cards in deck.cards().items():
            for name,main,bridge,leaf,trace in cards:
                proof = []
                if trace!="?":
                    proof = [oracle(main,bridge,leaf,*bits) for bits in product((0,1),repeat=2)]
                    _check(trace=="".join(r[0] for r in proof) and trace!="----","identity mismatch "+name)
                for lang,ext in LANGS.items():
                    if lang=="cpp" and deck is cleanup:
                        continue
                    s,a,b = source.render(lang,main,bridge,leaf)
                    _check((lang,s) not in seen and s.encode()[a:b]==b"blend(p, q)","duplicate or shifted input")
                    seen.add((lang,s))
                    key = lang+"-"+group+"-"+name
                    rows[key] = dict(id=key,file="Sketch."+ext,source=s,language=lang,start=a,end=b,
                        split=split,fact="call_contexts",options=OPTIONS,trace=trace,proof=proof,model="origin",
                        expected="unknown" if trace=="?" else "present" if "1" in trace else "absent",
                        group="protection" if trace=="?" else "regular")
    _check(len(rows)==312,"changed panel")
    return rows


def witness(c,f):
    return (f["site"]["byteOffset"]==dict(start=c["start"],end=c["end"]) and f["inputs"]==4
            and f["reached"]==[i for i,v in enumerate(c["trace"]) if v!="-"]
            and f["matching"]==[i for i,v in enumerate(c["trace"]) if v=="1"]
            and f["propagated"]==[i for i,r in enumerate(c["proof"]) if r[1]]
            and f["exceptional"]==[i for i,r in enumerate(c["proof"]) if r[2]])


class Trial(site_trial.Trial):
    def layer(self,scores):
        rows = json.loads(super().layer(scores))
        return _json([dict(r,previous="fact") if r["language"] in ("java","python") else r for r in rows])


trial = Trial(script=__file__,dependencies=(simple,cleanup,source,helper_local_cases),
              models=MODELS,rules=RULES,prefix="site",queue=QUEUE,tasks=tasks,witness=witness,root=ROOT)
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
