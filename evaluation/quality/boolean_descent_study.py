"""Grade input-specific return vs. recurrence on inert paper-folding examples."""
import json

from . import boolean_descent_cards as deck, event_requirement_study as syntax, site_trial
from .replay import _check, _json
from .scaling import HERE

ROOT = HERE/"results"/"boolean_descent"
MODELS = {"recursion":674}
QUEUE = "call-progress"


def _reference(steps):
    # Least fixed point on the four rows, using only the hand-written card.
    # An unresolved action propagates once its preceding calls can return.
    known = {}
    while True:
        next_known = dict(known)
        for row in range(4):
            x,y = row>>1,row&1
            values = {"":1,"true":1,"false":0,"x":x,"y":y,"!x":1-x,"!y":1-y}
            for test,action in steps:
                if not values[test]:
                    continue
                if action=="return":
                    next_known[row] = "0"
                    break
                if action=="?":
                    next_known[row] = "?"
                    break
                a,b = action
                target = values[a]*2 + values[b]
                if target not in known:
                    break
                if known[target]=="?":
                    next_known[row] = "?"
                    break
            else:
                next_known[row] = "0"
        if next_known==known:
            return "?" if "?" in known.values() else "".join(known.get(i,"1") for i in range(4))
        known = next_known


def _render(lang, steps):
    ext,header = syntax.gouache_cases._HEADERS[lang]
    py = lang=="python"
    lines = {"go":["package sketch"],"java":["class Studio {"]}.get(lang,[])
    if lang=="java":
        header = "static "+header
    eol = "" if py or lang=="go" else ";"
    lines.append(header.replace("draw(","fold("))
    for test,action in steps:
        if type(action) is tuple:
            body = "fold("+", ".join(syntax._spell(lang,v) for v in action)+")"
        else:
            body = "missing()" if action=="?" else action
        body += eol
        if test:
            guard = syntax._spell(lang,test)
            if py:
                body = "if "+guard+": "+body
            else:
                if lang not in ("rust","go"):
                    guard = "("+guard+")"
                body = "if "+guard+" { "+body+" }"
        lines.append("    "+body)
    if not py:
        lines.append("}")
    call = "fold(x, y)"
    lines.extend((header.replace("draw(","paint("),"    "+call+eol))
    if not py:
        lines.append("}")
    if lang=="java":
        lines.append("}")
    src = "\n".join(lines)+"\n"
    start = src.encode().rindex(call.encode())
    return "Studio."+ext,src,start,start+len(call)


def tasks():
    rows = {}
    for split,group in deck.cards().items():
        for title,label,steps in group:
            _check(label==_reference(steps),"hand trace disagrees with returning-row closure")
            for lang in syntax.gouache_cases._HEADERS:
                file,src,a,b = _render(lang,steps)
                key = "-".join((lang,split,title))
                rows[key] = dict(id=key,model="recursion",language=lang,file=file,source=src,
                      start=a,end=b,labels=label,fact="call_progress",options=dict(model="boolean"),
                      expected="unknown" if label=="?" else "present" if "1" in label else "absent",
                      split=split,group="protection" if label=="?" else "regular")
    _check(len(rows)==len({(c["language"],c["source"]) for c in rows.values()})==160,"duplicate probe")
    return rows


def _witness(c,f):
    label = c["labels"]
    return (f["model"]=="boolean" and f["inputs"]==4 and f["bypassed"]==[]
            and f["cycles"]==[i for i,b in enumerate(label) if b=="1"]
            and f["returns"]==[i for i,b in enumerate(label) if b=="0"]
            and f["site"]["byteOffset"]==dict(start=c["start"],end=c["end"]))


class Trial(site_trial.Trial):
    def layer(self,scores):
        return _json([dict(r,previous="pair") for r in json.loads(super().layer(scores))])


trial = Trial(script=__file__,dependencies=(deck,syntax,syntax.gouache_cases,syntax.calls,
              syntax.calls.operands_probe),models=MODELS,rules=syntax.calls.RULES,prefix="call",
              queue=QUEUE,tasks=tasks,witness=_witness,root=ROOT)
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
