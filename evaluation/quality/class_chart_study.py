"""Render the same hand-counted diagrams as seven source languages."""
import json
from . import class_chart_cards as deck, site_trial
from .replay import _check, _json
from .scaling import HERE

ROOT = HERE / "results" / "class_chart"
MODELS = {"depth":1074,"children":1086}
LANGS = dict(java="java",js="javascript",ts="typescript",tsx="tsx",ets="arkts",py="python",cpp="cpp")
RULES = {"class-"+ext:{"cpp":"class_specifier","py":"class_definition"}.get(ext,"class_declaration")
         for ext in LANGS}
QUEUE = "class-hierarchy"


def _render(ext,nodes):
    lines = []
    for name,base in nodes:
        decl = "class "+name
        if ext=="py":
            decl += ("("+base+")" if base else "")+": pass"
        else:
            if base:
                decl += (" : public " if ext=="cpp" else " extends ")+base
            decl += " {}"
        if name=="Pick":
            start = sum(len(line)+1 for line in lines)
            end = start+len(decl)
        lines.append(decl+(";" if ext=="cpp" else ""))
    return "\n".join(lines)+"\n", start, end


def tasks():
    rows = {}
    for split, group in deck.cards().items():
        for title, model, expected, value, nodes in group:
            _check(expected==("unknown" if value is None else "present" if value>2 else "absent")
                   and model in MODELS, "inconsistent threshold")
            for ext,lang in LANGS.items():
                source,a,b = _render(ext,nodes)
                key = "-".join((lang,split,title))
                rows[key] = dict(id=key,model=model,language=lang,file="Page."+ext,source=source,
                                 start=a,end=b,fact="class_hierarchy",options=dict(model=model,maximum=2),
                                 expected=expected,value=value,split=split,
                                 group="protection" if expected=="unknown" else "regular")
    _check(len(rows)==len({(r["language"],r["source"]) for r in rows.values()})==140,"duplicate diagram")
    return rows


def _witness(c,f):
    return (f["model"]==c["model"] and f["maximum"]==2 and f[c["model"]]==c["value"]
            and f["site"]["byteOffset"]==dict(start=c["start"],end=c["end"])
            and f["classes"][f["selection"]]["declaration"]==f["site"])


class Trial(site_trial.Trial):
    def layer(self,scores):
        return _json([dict(row,previous="pair") for row in json.loads(super().layer(scores))])


trial = Trial(script=__file__,dependencies=(deck,),models=MODELS,rules=RULES,prefix="class",
              queue=QUEUE,tasks=tasks,witness=_witness,root=ROOT)
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
