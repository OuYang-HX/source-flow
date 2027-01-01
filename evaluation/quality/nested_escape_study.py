"""Identity of a selected throw across multiple visits and an outer procedure."""
from collections import Counter
from itertools import product
import json

from . import escape_study as base, nested_escape_cards as cards, nested_escape_sources as source, site_trial
from .replay import _check, _json
from .scaling import HERE

ROOT = HERE/"results"/"nested_escape"
MODELS = dict(boundary=600,origin=248)
RULES,QUEUE = base.RULES,base.QUEUE


def oracle(main,bridge,leaf,p,q):
    returned,sent = object(),[]
    def invoke(body,x,y):
        flags = {"p":x,"q":y,"0":0,"1":1}
        def block(steps,caught=None):
            for step in steps:
                if type(step) is tuple:
                    op,left,right = step
                    if op=="catch":
                        out = block(left,caught)
                        if out is not None and out is not returned:
                            out = block(right,out)
                    else:
                        out = block(left if flags[op[0]]==int(op[1]) else right,caught)
                elif step=="throw":
                    return object()
                elif step=="again":
                    _check(caught is not None,"rethrow without a handler")
                    return caught
                elif step=="return":
                    return returned
                elif step=="focus":
                    out = invoke(leaf,x,y)
                    sent.append(out)
                else:
                    op,arguments = step.split()
                    out = invoke({"blend":bridge,"leaf":leaf}[op],*(flags[k] for k in arguments))
                if out is not None:
                    return out
            return None
        result = block(body)
        return None if result is returned else result

    out = invoke(main,p,q)
    mark = "-" if not sent else "1" if out is not None and any(v is out for v in sent) else "0"
    return mark,any(v is not None for v in sent),out is not None,min(len(sent),2)


def tasks():
    rows = {}
    for split,deck in cards.cards().items():
        counts = Counter()
        for title,main,bridge,leaf,trace in deck:
            proof = []
            if trace!="?" or "unknown" not in repr((main,bridge,leaf)):
                proof = [oracle(main,bridge,leaf,*bits) for bits in product((0,1),repeat=2)]
                actual = "".join(r[0] for r in proof)
                _check(actual==("----" if trace=="?" else trace),"trace mismatch "+title+" "+actual)
            expected = "unknown" if trace=="?" else "present" if "1" in trace else "absent"
            counts[expected] += 1
            for lang,ext in base.LANGS.items():
                opts = dict(base.OPTIONS,entry="service")
                if lang=="java":
                    opts["receiver"] = "exact"
                s,a,b = source.render(lang,main,bridge,leaf,split=="heldout")
                key = "-".join((lang,split,title))
                rows[key] = dict(id=key,file="Sketch."+ext,source=s,language=lang,start=a,end=b,
                                 split=split,fact="call_contexts",options=opts,trace=trace,proof=proof,
                                 model="boundary" if lang=="java" else "origin",expected=expected,
                                 group="protection" if trace=="?" else "regular")
        _check(counts==dict(present=4,absent=4,unknown=2),"changed identity distribution")
    _check(len(rows)==len({(r["language"],r["source"]) for r in rows.values()})==140,"duplicate calls")
    return rows


def witness(c,f):
    return (base.witness(c,f) and f.get("visits")==[v[3] for v in c["proof"]]
            and f["entry"]["byteOffset"]!=f["owner"]["byteOffset"])


class Trial(site_trial.Trial):
    def layer(self,scores):
        rows = json.loads(super().layer(scores))
        return _json([dict(r,previous="fact") if r["language"]=="python" else r for r in rows])


trial = Trial(script=__file__,dependencies=(cards,source,base,base.helper_local_cases),
              models=MODELS,rules=RULES,prefix="site",queue=QUEUE,tasks=tasks,witness=witness,root=ROOT)
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
