"""Whole drawing calls evaluated against two explicit absolute tolerances."""
import json
from . import (precision_cards as cards, precision_oracle as oracle, precision_sources as source,
               helper_local_cases, site_trial)
from .replay import _check, _json
from .scaling import HERE

ROOT = HERE/"results"/"precision"
LANGS = helper_local_cases._EXTENSIONS
RULES = {"site-"+ext:{"python":"call","java":"method_invocation"}.get(lang,"call_expression")
         for lang,ext in LANGS.items()}
MODES = {(bits,t):kind+str(bits) for bits in (32,64) for t,kind in
         (("0","exact"),("0.000001","tolerant"))}
MODELS = dict.fromkeys(MODES.values(),1339)
QUEUE = "argument-policy"


def tasks():
    rows,seen = {},{}
    for split,deck in cards.cards().items():
        for name,expr,tol,label in deck:
            for bits in (32,64):
                mode = MODES[bits,tol]
                if label is not None:
                    predicted,proof = oracle.compare(expr,bits,tol)
                    _check(predicted is label,"hand annotation mismatch: "+name)
                else:
                    proof = []
                for lang,ext in LANGS.items():
                    if bits==32 and lang in source._BINARY64_ONLY:
                        continue
                    s,a,b = source.render(lang,bits,expr)
                    _check(s.encode()[a:b]==b"show(point)","shifted precision selection")
                    identity = lang,s
                    entry = seen.setdefault(identity,(split,set()))
                    _check(entry[0]==split and mode not in entry[1],"duplicate or split leak")
                    entry[1].add(mode)
                    key = lang+"-"+mode+"-"+name
                    options = dict(model="binary-error",index=0,format="binary"+str(bits),tolerance=tol)
                    rows[key] = dict(id=key,file="Sketch."+ext,source=s,language=lang,start=a,end=b,
                        split=split,fact="argument_policy",options=options,proof=proof,model=mode,
                        expected="unknown" if label is None else "present" if label else "absent",
                        group="protection" if label is None else "regular")
    _check(len(rows)==420,"changed rounding panel")
    return rows


def witness(c,f):
    return (f["site"]["byteOffset"]==dict(start=c["start"],end=c["end"]) and f["index"]==0
            and f["format"]==c["options"]["format"] and c["proof"]==[
                {k:step[k] for k in ("op","rounding","error")} for step in f["steps"]])


class Trial(site_trial.Trial):
    def layer(self,scores):
        rows = json.loads(super().layer(scores))
        return _json([dict(r,previous="fact") if r["language"] not in ("python","c","cpp") else r
                      for r in rows])


trial = Trial(script=__file__,dependencies=(cards,oracle,source,helper_local_cases),models=MODELS,
              rules=RULES,prefix="site",queue=QUEUE,tasks=tasks,witness=witness,root=ROOT)
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
