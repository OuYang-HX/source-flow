"""Exit obligations across explicit throws, handlers and cleanup blocks."""
from itertools import product
import json

from . import (brush_finally_cards as cleanup, brush_unwind_cards as catches,
               brush_unwind_sources as source, helper_local_cases, site_trial)
from .replay import _check, _json
from .scaling import HERE

ROOT = HERE/"results"/"brush_unwind"
MODELS = dict(brush=460)
LANGS = {k:v for k,v in helper_local_cases._EXTENSIONS.items() if k not in ("rust","go","c")}
RULES = {"site-"+ext:{"python":"call","java":"method_invocation"}.get(lang,"call_expression")
         for lang,ext in LANGS.items()}
OPTIONS = dict(model="release-exit",branches="zero-tests",acquire="issue",release="retire",
               use="color",exits="explicit")
QUEUE = "handle-state"


def oracle(steps,p,q):
    values,closed,actions = {},set(),[]

    def run(items):
        for step in items:
            if type(step) is tuple:
                op,a,b = step
                if op in ("catch","finally"):
                    exit_kind = run(a)
                    if op=="catch" and exit_kind=="throw":
                        actions.append("catch")
                        exit_kind = run(b)
                    if op=="finally":
                        actions.append("finally")
                        exit_kind = run(b) or exit_kind
                        actions.append("end")
                else:
                    on = (p if op[0]=="p" else q)==int(op[1])
                    exit_kind = run(a if on else b)
                if exit_kind:
                    return exit_kind
            elif step in ("return","throw"):
                actions.append(step)
                return step
            elif step in ("first","second"):
                values["x" if step=="first" else "y"] = step
            elif step in ("alias","copy"):
                values["z" if step=="alias" else "w"] = values["x"]
            else:
                key,dst,*src = step.split()
                if key=="set":
                    values[dst] = values[src[0]]
                elif key in ("close","finish"):
                    closed.add(values[dst])
                else:
                    _check(key=="use" and dst in values,"missing brush effect")
        return None

    stop = run(steps) or "fallthrough"
    mark = "-" if "x" not in values else "0" if "first" in closed else "1"
    _check(mark!="1" or "throw" in actions,"unrelated missed cleanup")
    return mark,dict(termination=stop,jumps=actions)


def tasks():
    rows,seen = {},set()
    for group,deck in (("handler",catches),("cleanup",cleanup)):
        for split,cards in deck.cards().items():
            for name,steps,trace in cards:
                proof = []
                if trace!="?":
                    outcomes = [oracle(steps,*bits) for bits in product((0,1),repeat=2)]
                    _check(trace=="".join(v for v,_ in outcomes),"inconsistent release label: "+name)
                    proof = [r for _,r in outcomes]
                    _check(any(v!="-" and "throw" in r["jumps"] for v,r in outcomes),"no exception")
                for lang,ext in LANGS.items():
                    if lang=="cpp" and deck is cleanup:
                        continue
                    s,a,b = source.render(lang,steps)
                    _check((lang,s) not in seen and s.encode()[a:b]==b"issue(1)","duplicate or shifted input")
                    seen.add((lang,s))
                    key = lang+"-"+group+"-"+name
                    rows[key] = dict(id=key,file="Sketch."+ext,source=s,language=lang,start=a,end=b,
                        split=split,fact="handle_state",options=OPTIONS,trace=trace,proof=proof,model="brush",
                        expected="unknown" if trace=="?" else "present" if "1" in trace else "absent",
                        group="protection" if trace=="?" else "regular")
    _check(len(rows)==312,"changed panel")
    return rows


def ordinary():
    """Compare the same selected positions with the original normal-exit policy."""
    from collections import Counter
    from jstring.review import review
    from jstring.review_queue import select
    counts = Counter()
    for row in tasks().values():
        path,src = row["file"],row["source"].encode()
        a,b = row["start"],row["end"]
        hit = dict(file=path,ruleId="site-"+path.rsplit(".",1)[1],text=src[a:b].decode(),
                   range=dict(byteOffset=dict(start=a,end=b)))
        old = {k:v for k,v in OPTIONS.items() if k!="exits"}
        report = review(None,{path:src},[hit],whole_match=True,facts=row["fact"],contract=old)
        f = report["items"][0]["after"]["facts"][row["fact"]]
        counts[f["comparison"]] += 1
        counts["kept"] += int(bool(select(report,QUEUE)[0]))
    return dict(counts)


def witness(c,f):
    return (f["site"]["byteOffset"]==dict(start=c["start"],end=c["end"]) and f["inputs"]==4
            and f["reached"]==[i for i,v in enumerate(c["trace"]) if v!="-"]
            and f["matching"]==[i for i,v in enumerate(c["trace"]) if v=="1"]
            and sorted(i for r in f["paths"] for i in r["rows"])==[0,1,2,3]
            and all(c["proof"][i]==dict(termination=r["termination"],jumps=[j["kind"] for j in r["jumps"]])
                    for r in f["paths"] for i in r["rows"]))


class Trial(site_trial.Trial):
    def layer(self,scores):
        rows = json.loads(super().layer(scores))
        # The original exception-route inventory already includes two grammars.
        return _json([dict(r,previous="fact") if r["language"] in ("java","python") else r for r in rows])


trial = Trial(script=__file__,dependencies=(catches,cleanup,source,helper_local_cases),
            models=MODELS,rules=RULES,prefix="site",queue=QUEUE,tasks=tasks,witness=witness,root=ROOT)
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
